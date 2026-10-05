#!/usr/bin/env python3
"""物理不变量（T01）：S2 = 报告接口上移到 core + rewind 走标志而不匹配散文。

判什么（每条都有正控，和一条**真的会红**的反证）：

1. rewind 握手（行为）。GUI 时间轴往回溯（--scrub 12,8）之后：
   * 第二次请求必须 rewound=true，而且世界真的从 12 帧回到起点连续跑到 8 帧重建
     （world_frame_before/world_frame_after + rewinds >= 1，同一帧的字节由 frame_mismatch 追认）；
   * 一次**纯向前**的请求必须 rewound=false **而** physics_advanced=true。
     这条负控是必要的：否则 rewound 可能只是「物理开着」的同义语，正控也就没有分辨力。
   * profile=none 那一路必须给同一组键、明确的 false（「物理关」也有报告对象）。

2. 跨层只传标志不传散文（形状）。src/gui/timeline.cpp 与 src/eval/eval_probe_operator.cpp 的
   rewind 结论只许读报告里的 world_rewound 标志。命中任一条即红，并点名 文件:行：
   * 消费方在**代码或字符串**里出现散文 "physics world rewound"（注释里出现不算：判据不判措辞）；
   * 消费方在**代码**里对 warnings 做子串搜索（find( / npos / strstr / std::search）——
     这是同形状的另一种坏法：换一个针（例如 "world rebuilt"）也照样红。
   反证是把散文匹配放回**真实文件**的文本里（在内存副本上做，不动工作树），两条都必须红。

3. 物理开/关共用同一接口（形状）。src/physics/physics_stepper_impl.h 与类型名
   BulletPhysicsStepper 只许出现在步进器自己那两个文件里（实现头 + 它的 .cpp）；
   消费方一律走 core/physics_stepper.h 的接口与 physics/physics_stepper_factory.h 的工厂。
   谁再加一次 include 或 downcast，就会重新长出「物理关那条路没有报告对象」那类分支。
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

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
CHAIN = os.path.join(FIXTURES, "chain-hang.pmx")   # 5 个关节，资产自己让其中 4 个越界
TMP = os.path.join(ROOT, "build", "test-tmp", "t77-physics-invariants")

REWIND_FLAG = "world_rewound"
REWIND_PROSE = "physics world rewound"
CONSUMER_FILES = ("src/gui/timeline.cpp", "src/eval/eval_probe_operator.cpp")

IMPL_HEADER = "physics/physics_stepper_impl.h"
CONCRETE_TYPE = "BulletPhysicsStepper"
IMPL_ALLOWED = ("src/physics/bullet_physics_stepper.cpp", "src/physics/physics_stepper_impl.h")

SEARCH_TOKENS = ("find(", "npos", "strstr", "std::search")
# 命中判定看的是「warnings 所在那一行 ±N 行」：真实的那两处坏法都写成
#   for (const std::string &line : ...report().warnings) { if (line.find(...) != npos) ... }
# 这种跨行形状，只判同一行会漏掉它们（这条判据的第一版就漏了，反证当场把它抓住）。
SEARCH_WINDOW = 2


# ------------------------------------------------------------------ GUI 时间轴探针

def run_gui(*argv, **kwargs):
    """起一次窗口进程。**只读**命令逐字一样就只起一次窗口（记忆是全仓唯一一份，在
    `test_13_gui_shell` 里；票 18 第 1 项）：读数只由被测二进制与那一行 argv 决定。"""
    timeout = kwargs.pop("timeout", 600)
    if kwargs:
        raise TypeError("run_gui got an unexpected keyword argument: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_TIMELINE_WRITE_EDIT"):
        env.pop(name, None)
    key = launch_key(environment.exe, argv, env)
    if key in SAME_COMMAND:
        return SAME_COMMAND[key]
    proc = subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)
    if not produces_product(argv):
        SAME_COMMAND[key] = proc
    return proc


def timeline_dump(name, *argv):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_gui("timeline_dump", "--output", path, "--model", MODEL, "--motion", MOTION, *argv)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


# ------------------------------------------------------------------ 词法：注释 / 字符串

def lex_lines(text):
    """一遍扫描，给出两份**按行对齐**的文本：(去掉注释, 去掉注释与字符串内容)。

    为什么要两份：散文出现在**字符串**里也算命中（那正是「把结论接回散文」的形状），而注释里的
    同一串不算 —— 注释的措辞由评审管，判据不判措辞。字符串里的换行要单独开一行，否则行号会错位。
    """
    no_comments = [[]]
    code_only = [[]]

    def new_line():
        no_comments.append([])
        code_only.append([])

    i, n = 0, len(text)
    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if c == "\n":
            new_line()
            i += 1
            continue
        if c == "/" and nxt == "/":
            end = text.find("\n", i)
            i = n if end < 0 else end
            continue
        if c == "/" and nxt == "*":
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            for char in text[i:end]:
                if char == "\n":
                    new_line()
            i = end
            continue
        if c == "R" and nxt == '"':
            open_at = text.find("(", i + 2)
            delim = text[i + 2:open_at] if open_at >= 0 else ""
            end = text.find(")" + delim + '"', open_at + 1) if open_at >= 0 else -1
            end = n if end < 0 else end + len(delim) + 2
            while i < end:
                char = text[i]
                no_comments[-1].append(char)
                code_only[-1].append(char)   # 原始字符串是产品文本，不算注释
                if char == "\n":
                    new_line()
                i += 1
            continue
        if c == '"' or c == "'":
            quote = c
            no_comments[-1].append(c)
            code_only[-1].append(c)
            i += 1
            while i < n:
                char = text[i]
                if char == "\\" and i + 1 < n:
                    no_comments[-1].append(text[i:i + 2])
                    code_only[-1].append("  ")
                    if text[i + 1] == "\n":
                        new_line()
                    i += 2
                    continue
                no_comments[-1].append(char)
                code_only[-1].append(char if char == quote else " ")
                i += 1
                if char == quote:
                    break
                if char == "\n":
                    new_line()
            continue
        no_comments[-1].append(c)
        code_only[-1].append(c)
        i += 1
    return ["".join(parts) for parts in no_comments], ["".join(parts) for parts in code_only]


def source_files(root):
    found = []
    for base, _dirs, names in os.walk(os.path.join(root, "src")):
        for name in names:
            if name.endswith((".cpp", ".h")):
                found.append(os.path.relpath(os.path.join(base, name), root).replace("\\", "/"))
    return sorted(found)


def load_pairs(root, rels):
    pairs = []
    for rel in rels:
        path = os.path.join(root, rel.replace("/", os.sep))
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace", newline="") as handle:
            pairs.append((rel, handle.read()))
    return pairs


def patch_pairs(pairs, victim, anchor, replacement):
    """把 anchor 换成 replacement（只换一次），其余原样 —— 反证就在真实文件的文本上做。"""
    out = []
    for rel, text in pairs:
        if rel != victim:
            out.append((rel, text))
            continue
        if anchor not in text:
            raise AssertionError("the counter-evidence anchor is not in %s (the criterion has come adrift from the code): %r" % (victim, anchor))
        out.append((rel, text.replace(anchor, replacement, 1)))
    return out


# ------------------------------------------------------------------ 判据 2：只传标志

def prose_conclusion_offenders(pairs):
    offenders = []
    for rel, text in pairs:
        no_comments, code_only = lex_lines(text)
        for index, line in enumerate(no_comments, start=1):
            if REWIND_PROSE in line:
                offenders.append("%s:%d matched the prose %r (the consumer must not know this sentence)"
                                 % (rel, index, REWIND_PROSE))
        for index, line in enumerate(code_only):
            if "warnings" not in line:
                continue
            window = range(max(0, index - SEARCH_WINDOW), min(len(code_only), index + SEARCH_WINDOW + 1))
            hit = None
            for near in window:
                for token in SEARCH_TOKENS:
                    if token in code_only[near]:
                        hit = (token, near + 1)
                        break
                if hit is not None:
                    break
            if hit is not None:
                offenders.append("%s:%d matched a substring search on warnings（%r 在第 %d 行）："
                                 "(another needle still lands on the prose conclusion)" % (rel, index + 1, hit[0], hit[1]))
    return offenders


def missing_flag_readers(pairs):
    problems = []
    seen = {rel for rel, _text in pairs}
    for rel in CONSUMER_FILES:
        if rel not in seen:
            problems.append("%s is not on the scan surface (a criterion that scans an empty set has no discriminating power)" % rel)
            continue
        text = dict(pairs)[rel]
        if REWIND_FLAG not in "".join(lex_lines(text)[1]):
            problems.append("%s does not read %s: the verdict does not come from the flag" % (rel, REWIND_FLAG))
    return problems


# ------------------------------------------------------------------ 判据 3：同一接口

def concrete_type_offenders(pairs):
    offenders = []
    for rel, text in pairs:
        if rel in IMPL_ALLOWED:
            continue
        _no_comments, code_only = lex_lines(text)
        for index, line in enumerate(code_only, start=1):
            if IMPL_HEADER in line:
                offenders.append("%s:%d the consumer includes the implementation header %s" % (rel, index, IMPL_HEADER))
            if CONCRETE_TYPE in line:
                offenders.append("%s:%d the consumer names the concrete implementation type %s (the downcast back door)"
                                 % (rel, index, CONCRETE_TYPE))
    return offenders


# ------------------------------------------------------------------ 判据 1：rewind 是标志

class RewindIsAFlagNotProseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.back_proc, cls.back = timeline_dump("backwards", "--scrub", "12,8")
        cls.forward_proc, cls.forward = timeline_dump("forward", "--scrub", "0,4")
        cls.off_proc, cls.off = timeline_dump("backwards-none", "--scrub", "12,8",
                                              "--profile", "none")
        for label, proc, data in (("往回溯", cls.back_proc, cls.back),
                                  ("纯向前", cls.forward_proc, cls.forward),
                                  ("profile=none", cls.off_proc, cls.off)):
            if proc.returncode != 0 or data is None:
                raise AssertionError("%s that timeline dump run failed:\n%s\n%s"
                                     % (label, text_of(proc), proc.stderr))

    def test_scrubbing_backwards_reports_the_world_rebuilt_from_the_start_frame(self):
        self.assertEqual([s["frame"] for s in self.back["requests"]], [12, 8])
        first, second = self.back["requests"]
        self.assertFalse(first["rewound"], "the first one (frame 12) is purely forward and must not report a rewind: %r" % (first,))
        self.assertTrue(second["rewound"],
                        "after scrubbing back to frame 8 the stepper report must carry the world_rewound flag: %r" % (second,))
        self.assertEqual(second["world_frame_before"], 12, second)
        self.assertEqual(second["world_frame_after"], 8, second)
        self.assertGreaterEqual(self.back["rewinds"], 1, self.back.get("log"))
        self.assertFalse(second["frame_mismatch"],
                         "after the rebuild the bytes of the same frame have to be identical bit for bit: %r" % (second,))
        self.assertTrue(second["physics_advanced"], second)

    def test_a_forward_only_request_is_not_a_rewind_but_does_advance_physics(self):
        self.assertEqual([s["frame"] for s in self.forward["requests"]], [0, 4])
        for sample in self.forward["requests"]:
            self.assertFalse(sample["rewound"],
                             "a purely forward request does not rebuild the world, so rewound must not be true: %r" % (sample,))
            self.assertTrue(sample["physics_advanced"],
                            "the negative control has to show rewound is not a synonym of physics-on, "
                            "so physics really has to have advanced  along the way: %r" % (sample,))
        self.assertEqual(self.forward["rewinds"], 0)

    def test_physics_off_answers_the_same_questions_with_false(self):
        self.assertEqual([s["frame"] for s in self.off["requests"]], [12, 8])
        for sample in self.off["requests"]:
            self.assertIn("rewound", sample)
            self.assertFalse(sample["rewound"], sample)
            self.assertFalse(sample["physics_advanced"], sample)
        self.assertEqual(sorted(self.off["requests"][0].keys()),
                         sorted(self.back["requests"][0].keys()),
                         "physics off and physics on have to give the same set of keys (a missing report is not a state)")


# ------------------------------------------------------------------ 判据：帧内推进量由世界证明

PROBE_FRAMES = 5
PROBE_SUBSTEPS = 2


def cli_exe():
    explicit = os.environ.get("MMDM_EXE")
    fallback = os.path.join(ROOT, "build", "mmdm.exe")
    if explicit:
        if os.path.isfile(explicit):
            return explicit
        raise AssertionError("$MMDM_EXE was given explicitly but it is not a file: %s (an explicit value that points at nothing is a red)" % explicit)
    if os.path.isfile(fallback):
        return fallback
    raise unittest.SkipTest(
        "%s is missing (this criterion has to run the physics_probe injection seam on the CLI).\n"
        "     candidates searched (in order):\n"
        "       1) $MMDM_EXE -> %s\n"
        "       2) %s -> missing\n"
        "     how to complete it: mise run build (MMDM_QT_ROOT=<Qt install root>)"
        % (fallback, "<not set>", fallback))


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


class CrossLayerPassesFlagsNotProseTest(unittest.TestCase):
    def test_the_real_consumers_read_the_flag_and_do_not_know_the_prose(self):
        pairs = load_pairs(ROOT, CONSUMER_FILES)
        self.assertEqual(len(pairs), len(CONSUMER_FILES), [rel for rel, _t in pairs])
        self.assertEqual(prose_conclusion_offenders(pairs), [])
        self.assertEqual(missing_flag_readers(pairs), [])
        for rel, text in pairs:
            self.assertGreater(len("".join(lex_lines(text)[1])), 5000,
                               "%s it read too little code, the scanner may have read the wrong file" % rel)

    def test_putting_the_prose_match_back_into_the_gui_is_red_and_names_the_line(self):
        pairs = load_pairs(ROOT, CONSUMER_FILES)
        self.assertEqual(prose_conclusion_offenders(pairs), [],
                         "the control group (the untouched file) is already red: this criterion has no discriminating power")
        patched = patch_pairs(pairs, "src/gui/timeline.cpp",
                              "        if (!owned_stepper_->report().world_rewound) {",
                              '        bool reported = false;\n'
                              '        for (const std::string &line : owned_stepper_->report().warnings) {\n'
                              '            if (line.find("' + REWIND_PROSE + '") != std::string::npos) reported = true;\n'
                              '        }\n'
                              '        if (!reported) {')
        offenders = prose_conclusion_offenders(patched)
        self.assertTrue(any(o.startswith("src/gui/timeline.cpp:") and REWIND_PROSE in o
                            for o in offenders),
                        "putting the prose match back into the GUI did not go red: %r" % (offenders,))

    def test_a_paraphrased_needle_is_red_too(self):
        pairs = load_pairs(ROOT, CONSUMER_FILES)
        patched = patch_pairs(pairs, "src/eval/eval_probe_operator.cpp",
                              "        const bool rewound = stepper_a->report().world_rewound;",
                              '        bool rewound = false;\n'
                              '        for (const std::string &line : stepper_a->report().warnings) {\n'
                              '            if (line.find("world rebuilt") != std::string::npos) rewound = true;\n'
                              '        }')
        offenders = prose_conclusion_offenders(patched)
        self.assertTrue(any(o.startswith("src/eval/eval_probe_operator.cpp:") and "warnings" in o
                            for o in offenders),
                        "the prose conclusion under a different needle was not caught (the criterion only knows that one sentence): %r" % (offenders,))


class PhysicsOffSharesTheSameInterfaceTest(unittest.TestCase):
    def test_the_concrete_stepper_is_named_only_by_its_own_two_files(self):
        rels = source_files(ROOT)
        self.assertGreaterEqual(len(rels), 150,
                                "it only scanned %d src/**/*.{cpp,h} files: the scanner missed a whole directory" % len(rels))
        for rel in IMPL_ALLOWED:
            self.assertIn(rel, rels, "%s is not in the scanned listing" % rel)
        offenders = concrete_type_offenders(load_pairs(ROOT, rels))
        self.assertEqual(offenders, [],
                         "the consumer grew another path to the concrete implementation (physics on/off no longer share one interface):\n"
                         + "\n".join(offenders))
        # 防空洞：那两个文件里必须真的出现，否则「只许它们出现」是空的。
        allowed_text = "".join(text for _rel, text in load_pairs(ROOT, IMPL_ALLOWED))
        self.assertIn(CONCRETE_TYPE, allowed_text)
        self.assertIn(IMPL_HEADER, allowed_text)

    def test_a_downcast_in_a_consumer_is_red(self):
        rels = ("src/bake/bake_operator.cpp",)
        pairs = load_pairs(ROOT, rels)
        self.assertEqual(concrete_type_offenders(pairs), [],
                         "the control group (the untouched file) is already red: this criterion has no discriminating power")
        patched = patch_pairs(pairs, rels[0],
                              "    NullPhysicsStepper null_stepper;",
                              "    if (auto* bullet = dynamic_cast<BulletPhysicsStepper*>(stepper); "
                              "bullet != nullptr) { (void)bullet; }\n"
                              "    NullPhysicsStepper null_stepper;")
        offenders = concrete_type_offenders(patched)
        self.assertTrue(any(o.startswith("src/bake/bake_operator.cpp:") and CONCRETE_TYPE in o
                            for o in offenders),
                        "putting the downcast back into the consumer did not go red: %r" % (offenders,))


# ------------------------------------------------------------------ 判据：非有限值必须可见

FEASIBILITY_LINE = re.compile(
    r"feasibility \(zero tolerance[^)]*\), pre-roll end frame -?\d+: translation "
    r"(?P<violating>\d+)/(?P<judged>\d+) out of range")


def feasibility_counts(text):
    """从 stdout 读「盒子里越界的关节数 / 判过的关节数」（预滚结束帧那一行）。"""
    for line in text.splitlines():
        match = FEASIBILITY_LINE.search(line)
        if match:
            return int(match.group("violating")), int(match.group("judged"))
    return None


def probe_cli(name, argv):
    """在 fixture 上跑一次 physics_probe（不落 --output，只看 stdout）。"""
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([cli_exe(), "physics_probe", "--model", CHAIN, "--frames", "3", *argv],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600, cwd=ROOT)


class ANonFiniteMeasurementIsVisibleTest(unittest.TestCase):
    """非有限值不许被读成「在盒内」。NaN 与任何数比都是假，而「excess > worst」与「worst > 0」在它
    上面也都是假 —— 于是零容差的盒子里它今天会静默漏过去。这条判据要的是：NaN 必须被计成**越界**。

    注入是 --corrupt_nan 1（把 NaN 放进第一个刚体的静置原点 = feasibility 的量测那一侧）。判据判的
    是**差分**：注入的那个 NaN 必须让「越界数」恰好 +1，而「判过的关节数」不动。这个 fixture 自己
    那几个越界是怎么来的不在这条判据的射程内（可行性只报不判），所以基线不写死成某个数。
    """

    @classmethod
    def setUpClass(cls):
        cls.clean_proc = probe_cli("nan-clean", [])
        cls.nan_proc = probe_cli("nan-corrupt", ["--corrupt_nan", "1"])
        cls.clean = feasibility_counts(text_of(cls.clean_proc))
        cls.nan = feasibility_counts(text_of(cls.nan_proc))
        if cls.clean is None or cls.nan is None:
            raise AssertionError("cannot read the feasibility line:\n%s" % text_of(cls.clean_proc))

    def test_the_clean_run_reports_the_asset_s_own_violations(self):
        violating, judged = self.clean
        self.assertEqual(judged, 5, "chain-hang has 5 joints: %r" % (self.clean,))
        self.assertLess(violating, judged,
                        "the clean run must leave joints that do not go out of bounds, otherwise this criterion cannot see a difference: %r" % (self.clean,))

    def test_a_nan_measurement_is_counted_as_out_of_range(self):
        self.assertEqual(self.nan[1], self.clean[1],
                         "the injection must not change the number of judged joints: %r vs %r" % (self.nan, self.clean))
        self.assertEqual(self.nan[0], self.clean[0] + 1,
                         "a NaN was read as inside the box: in a zero-tolerance box it has to count as out of bounds (%r vs %r)"
                         % (self.nan, self.clean))
        self.assertIn("--corrupt_nan 1", text_of(self.nan_proc),
                      "the injection has to name itself (otherwise this run looks like a normal one)")


# ------------------------------------------------------------------ 判据：写回那一端的非有限闸门

#: 缝的形状：把非有限值喂进**写回那一端的输入本身** —— 一颗 mode 1（physics）刚体的静置**朝向**
#: （欧拉角）在 PMX 字节里是 NaN。改的是夹具的**副本**，原资产一个字不动。
#:
#: 为什么只有这一处形状能到写回那一端（另外三条路都实测过，见
#: .scratch/physics-structure/evidence/nonfinite-gates.md）：
#:   * --corrupt_nan 1 改的是 rigid_bodies[0]，而本夹具的 body 0 是**模式 0**（骨骼驱动）：
#:     end_frame 里模式 0 直接 continue（物理不反向写）⇒ 那个 NaN 到不了写回那一端。票面
#:     「这一版 --corrupt_nan 注入的 NaN 到不了回写那一端」的实测因此成立（下面也复现它）。
#:   * 任何把刚体**位置**变成非有限的缝，都会先被 physics_probe 自己那条「body position 必须有限」
#:     的检查拦住（physics_probe_operator.cpp 的 physics produced non-finite body position values）
#:     ⇒ 仪器先红、判据判不到写回那一端（实测：链式夹具上 NaN 经过关节把所有人的位置都染成 NaN）。
#:   * 把 NaN 喂进 mode 1 宿主的**骨姿态**（票面的另一个建议）能到写回那一端的唯一一条路是
#:     「预滚关闭 + 无关节」，而这条路上任何关节都会把 NaN 传成位置 NaN ⇒ 同上被拦住。
#: 朝向非有限、位置有限的刚体恰好只让**写回值**（body * inverse_offset）非有限：位置不进 NaN，
#: 探针那条检查不响，而 end_frame 的输入真的非有限 —— 这就是「可达」。
NONFINITE_FIXTURE = os.path.join(FIXTURES, "single-body-drop.pmx")   # body 0 = 模式 0、body 1 = 模式 1
NONFINITE_BODY = "落下物"          # 夹具里那颗 mode 1 刚体（骨表：0 全ての親 / 1 地面 / 2 落下物）
NONFINITE_BONE = 2                 # 它的宿主骨在骨表里的下标
NONFINITE_GATE_ENV = "MMDM_PHYSICS_NO_WRITEBACK_GATE"
NONFINITE_GATE_LINE = "non-finite write-back refused at frame"
NONFINITE_CHANNEL_SIZE = 8              # --output 的 frames[].bones[]: [px,py,pz, rx,ry,rz,rw, physics_driven]


def nan_writeback_fixture():
    """夹具副本：把 mode 1 刚体「落下物」的静置朝向的第一个欧拉角写成 NaN（位置保持有限）。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "nan-writeback.pmx")
    data = fixture_bytes.patched_body_floats(
        fixture_bytes.read_bytes(NONFINITE_FIXTURE), [(NONFINITE_BODY, "rotation[0]", float("nan"))])
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def nonfinite_writeback_probe(name, model=None, red_arm=False):
    """跑一次 physics_probe 并把 --output 读回来。red_arm=True 只给这一次子进程设反证开关。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    env = dict(os.environ)
    env.pop(NONFINITE_GATE_ENV, None)
    if red_arm:
        env[NONFINITE_GATE_ENV] = "1"
    proc = subprocess.run([cli_exe(), "physics_probe", "--model", model or NONFINITE_FIXTURE,
                           "--frames", "2", "--output", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600, cwd=ROOT, env=env)
    report = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            report = json.load(handle)
    return proc, report


def nonfinite_channel_reading(report, frame=0, bone=NONFINITE_BONE):
    """姿态通道里那根骨那一帧的读数（就是步进器 report().bones 那一份）。"""
    reading = report["frames"][frame]["bones"][bone]
    assert len(reading) == NONFINITE_CHANNEL_SIZE, "the shape of the pose-channel reading changed: %r" % (reading,)
    return reading


def quat_length(reading):
    return (reading[3] ** 2 + reading[4] ** 2 + reading[5] ** 2 + reading[6] ** 2) ** 0.5


class TheWriteBackEndHasANonFiniteGateTest(unittest.TestCase):
    """不变量：非有限的输入必须**可见**（点名），且**不许进姿态通道**。

    end_frame 是唯一一条「刚体 → 骨 / 姿态通道」的路，所以闸门在这里。判据读的是**结果**：
    ① 审计正文点名了（哪一颗刚体、哪一根骨、哪一帧、哪一侧非有限）；
    ② 姿态通道里留下的还是那个**有限的 FK 姿态**（physics_driven=0，四元数是单位四元数）。

    红臂（同一棵树、同一个二进制，只多一个开关 $MMDM_PHYSICS_NO_WRITEBACK_GATE=1）：去掉闸门之后
    同一跑里姿态通道拿到的是那次非有限写回 —— 它被 JSON 打印器洗成 0（src/io/json_writer.cpp 的
    json::number：非有限值印成 "0"），于是读通道的人看到一个**看起来正常的 0**、physics_driven=1。
    这正是这条闸门存在的理由：非有限值不许被洗干净了接着往下走。
    """

    @classmethod
    def setUpClass(cls):
        cls.injected = nan_writeback_fixture()
        cls.gated_proc, cls.gated = nonfinite_writeback_probe("writeback-gated", model=cls.injected)
        cls.red_proc, cls.red = nonfinite_writeback_probe("writeback-red", model=cls.injected, red_arm=True)
        cls.clean_proc, cls.clean = nonfinite_writeback_probe("writeback-clean")
        for label, proc, report in (("the gated run", cls.gated_proc, cls.gated),
                                    ("the red-arm run", cls.red_proc, cls.red),
                                    ("the non-injected positive control", cls.clean_proc, cls.clean)):
            if report is None:
                raise AssertionError("%s did not write --output (rc=%s):\n%s"
                                     % (label, proc.returncode, text_of(proc)[:1200]))

    def test_the_gate_names_the_body_and_the_bone_it_refused(self):
        text = text_of(self.gated_proc)
        self.assertIn(NONFINITE_GATE_LINE, text,
                      "the gate did not name what it refused (naming is the half this criterion judges):\n" + text[:2000])
        line = [row for row in text.splitlines() if NONFINITE_GATE_LINE in row][0]
        for token in ("rigid body 1", NONFINITE_BODY, "bone %d" % NONFINITE_BONE, "mode physics",
                      "frame 0", "NOT finite"):
            self.assertIn(token, line, "the verdict is missing %r:\n%s" % (token, line))
        self.assertNotIn(NONFINITE_GATE_LINE, text_of(self.clean_proc),
                         "the run without the injection reported the gate too -- that means the gate is not triggered by the injection")

    def test_the_pose_channel_keeps_the_finite_fk_pose(self):
        reading = nonfinite_channel_reading(self.gated)
        self.assertFalse(reading[7], "the gate let it through: this bone is still marked physics_driven: %r" % (reading,))
        self.assertTrue(all(float(component) == float(component) for component in reading[:7]),
                        "a NaN was left in the pose channel: %r" % (reading,))
        self.assertAlmostEqual(quat_length(reading), 1.0, places=6,
                               msg="what remains after the gate has to be a real pose (a unit quaternion): %r" % (reading,))
        self.assertGreater(abs(reading[1]), 1.0e-3,
                           "the position of the FK pose has to be non-zero (otherwise not-written-back and wrote-back-zero cannot be told apart): %r" % (reading,))

    def test_the_clean_run_proves_the_write_back_normally_happens(self):
        reading = nonfinite_channel_reading(self.clean)
        self.assertTrue(reading[7],
                        "in the non-injected run this rigid body has to be written back as usual (otherwise the not-written-back criterion above has no discriminating power): %r"
                        % (reading,))

    def test_without_the_gate_the_non_finite_lands_in_the_channel(self):
        text = text_of(self.red_proc)
        self.assertNotIn(NONFINITE_GATE_LINE, text, "the switch was set yet the gate is still reported:\n" + text[:1200])
        reading = nonfinite_channel_reading(self.red)
        self.assertTrue(reading[7], "with the gate removed the write-back did not happen: %r" % (reading,))
        self.assertNotAlmostEqual(quat_length(reading), 1.0, places=6,
                                  msg="with the gate removed the channel should hold that non-finite write-back (the quaternion length is no longer 1): %r"
                                      % (reading,))
        self.assertEqual(reading[0:7], [0.0] * 7,
                         "the red-arm readings should be the non-finite values washed into 0 by the JSON printer (both position and quaternion): %r" % (reading,))

    def test_the_old_seam_really_cannot_reach_the_write_back(self):
        """票面那条实测（--corrupt_nan 的 NaN 到不了回写那一端）在改动之后仍然成立，而且现在有了
        原因：它改的是模式 0 的刚体（不回写），而位置 NaN 先被探针自己的发散检查拦住。"""
        proc = probe_cli("nan-no-writeback", ["--corrupt_nan", "1"])
        text = text_of(proc)
        self.assertNotIn(NONFINITE_GATE_LINE, text,
                         "the NaN of --corrupt_nan claimed to have reached the write-back end:\n" + text[:1200])
        self.assertIn("physics produced non-finite body position values", text,
                      "the shape of the result of the old-seam run changed:\n" + text[:1200])

# ------------------------------------------------------------------ 判据：bake 求值范围的非有限闸门

#: 缝的形状：**输入资产自己带着非有限浮点** —— 把夹具动作 single-body-drop.vmd 的第一根骨键的
#: position.x 写成 NaN（副本；原资产一个字不动）。为什么这算可达：VMD 的关键帧就是 IEEE 浮点，
#: 读侧到今天为止没有任何一层校验有限性，所以一份损坏 / 手改的动作会原样走到求值器里。
NONFINITE_MOTION_SOURCE = os.path.join(FIXTURES, "single-body-drop.vmd")
NONFINITE_BAKE_MODEL = os.path.join(FIXTURES, "single-body-drop.pmx")
VMD_POSITION_OFFSET = 19          # 骨键里 position(3f) 的偏移：name[15] + frame u32（同 fixture_bytes 的读法）
BAKE_GATE_ENV = "MMDM_BAKE_NO_NONFINITE_GATE"
BAKE_GATE_LINE = "produced non-finite numbers"


def nan_motion_fixture():
    """夹具副本：第一根骨键的 position.x = NaN（只改一个浮点，其余字节原样）。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "nan-motion.vmd")
    data = bytearray(fixture_bytes.read_bytes(NONFINITE_MOTION_SOURCE))
    first = fixture_bytes.vmd(bytes(data))["bone_keys"][0]
    struct.pack_into("<f", data, first["offset"] + VMD_POSITION_OFFSET, float("nan"))
    with open(path, "wb") as handle:
        handle.write(bytes(data))
    return path, first["name"], first["frame"]


def nonfinite_bake_probe(name, motion, red_arm=False):
    """跑一次 bake（0..2 帧 + --ground-truth），把 (proc, 输出目录, ground-truth 路径) 交回。"""
    out = os.path.join(TMP, name)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    env = dict(os.environ)
    env.pop(BAKE_GATE_ENV, None)
    if red_arm:
        env[BAKE_GATE_ENV] = "1"
    truth = os.path.join(out, "truth.jsonl")
    proc = subprocess.run([cli_exe(), "bake", "--model", NONFINITE_BAKE_MODEL, "--motion", motion,
                           "--output-dir", out, "--start", "0", "--end", "2",
                           "--ground-truth", truth],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=900, cwd=ROOT, env=env)
    return proc, out, truth


def baked_products(out):
    """输出目录里的产物（目录不存在 / 空 = 没有产物）。"""
    if not os.path.isdir(out):
        return []
    return sorted(os.path.join(out, name) for name in os.listdir(out))


def vmd_non_finite_keys(path):
    """**结构化**地判产物：解析 baked VMD 的骨键，列出 position/rotation 含非有限数的键。

    为什么不扫文本：VMD 是二进制，NaN 是 4 个字节（7f c0 00 00 之类），而 JSON 那一端的打印器
    把非有限值印成 0（src/io/json_writer.cpp 的 json::number）—— 文本扫描对这两边都没有分辨力。"""
    parsed = fixture_bytes.vmd(fixture_bytes.read_bytes(path))
    bad = []
    for key in parsed["bone_keys"]:
        values = tuple(key["position"]) + tuple(key["rotation"])
        if not all(math.isfinite(value) for value in values):
            bad.append((key["name"], key["frame"]))
    return bad


class TheEvaluationRangeHasANonFiniteGateTest(unittest.TestCase):
    """不变量：产物里不出现非有限数，而非有限的输入必须**可见**（点名）。

    bake 的求值范围（evaluate_range：可见帧那一趟 + 自洽核对的两趟重放）是唯一一处「帧 → 姿态」，
    所以闸门在那里：遇到非有限值 ⇒ 点名（哪一帧、哪根骨、哪一半）+ **拒绝产出**（rc 非 0、输出目录
    里没有产物、暂存文件被删掉）。

    为什么是拒绝而不是「把非有限值换成一个有限值再写下去」：JSON 那一端的打印器本来就把非有限值
    印成 0（json::number），所以「换一个数」= 让产物带着一个**看起来正常的 0** 出门 —— 那正是这条
    不变量要消灭的静默通过。

    红臂（同一棵树、同一个二进制，只多一个开关 $MMDM_BAKE_NO_NONFINITE_GATE=1）：去掉门 ⇒ 同一跑
    rc=0，而 baked VMD 的**浮点字节**里真的有非有限值（结构化判：解析骨键、逐一 isfinite）。
    """

    @classmethod
    def setUpClass(cls):
        cls.motion, cls.bone_name, cls.bone_frame = nan_motion_fixture()
        cls.gated_proc, cls.gated_out, cls.gated_truth = nonfinite_bake_probe("nan-bake-gated", cls.motion)
        cls.red_proc, cls.red_out, cls.red_truth = nonfinite_bake_probe("nan-bake-red", cls.motion, red_arm=True)
        cls.clean_proc, cls.clean_out, cls.clean_truth = nonfinite_bake_probe("nan-bake-clean",
                                                                             NONFINITE_MOTION_SOURCE)

    def test_the_gate_names_the_frame_and_the_bone(self):
        text = text_of(self.gated_proc)
        self.assertNotEqual(self.gated_proc.returncode, 0,
                            "the non-finite evaluation range ran green:\n" + text[:2000])
        self.assertIn(BAKE_GATE_LINE, text, "the gate named nothing:\n" + text[:2000])
        line = [row for row in text.splitlines() if BAKE_GATE_LINE in row][0]
        self.assertIn("frame %d" % self.bone_frame, line)
        self.assertIn("bone 0", line)
        self.assertIn(self.bone_name, line)
        self.assertIn("position", line)
        self.assertIn("NO product", line)

    def test_the_refused_bake_writes_no_product(self):
        self.assertEqual([], baked_products(self.gated_out),
                         "the refusing run left a product behind: %r" % (baked_products(self.gated_out),))
        self.assertFalse(os.path.isfile(self.gated_truth), "the refusing run still wrote --ground-truth")

    def test_the_clean_bake_writes_products_and_none_of_them_carries_a_non_finite_number(self):
        self.assertEqual(self.clean_proc.returncode, 0, text_of(self.clean_proc)[:2000])
        products = baked_products(self.clean_out)
        names = [os.path.basename(path) for path in products]
        self.assertTrue(any(name.endswith("_baked.vmd") for name in names), names)
        self.assertIn("manifest.json", names, names)
        self.assertTrue(os.path.isfile(self.clean_truth))
        vmd = [path for path in products if path.endswith(".vmd")][0]
        self.assertEqual([], vmd_non_finite_keys(vmd), "the VMD of the clean run holds non-finite floats")
        for path in products + [self.clean_truth]:
            raw = fixture_bytes.read_bytes(path)
            self.assertNotIn(b"nan", raw.lower(), path)
            self.assertNotIn(b"inf", raw.lower(), path)

    def test_without_the_gate_the_product_carries_the_non_finite_value(self):
        self.assertEqual(self.red_proc.returncode, 0,
                         "with the gate removed this run should run as usual (that is the whole point of the red arm):\n"
                         + text_of(self.red_proc)[:2000])
        vmd = [path for path in baked_products(self.red_out) if path.endswith(".vmd")]
        self.assertEqual(1, len(vmd), baked_products(self.red_out))
        bad = vmd_non_finite_keys(vmd[0])
        self.assertTrue(bad, "with the gate removed the VMD should hold non-finite floats (otherwise this criterion spins on nothing)")
        self.assertIn((self.bone_name, self.bone_frame), bad,
                      "the injected bone is not among the non-finite keys: %r" % (bad,))
        raw = fixture_bytes.read_bytes(self.red_truth)
        self.assertNotIn(b"nan", raw.lower(),
                         "nan showed up in the --ground-truth JSON: the json::number reading changed,"
                         "so this criterion (whose product side looks at binary floats, not text) has to be looked at again")

    def test_the_red_arm_only_moved_the_injected_key(self):
        """反证三问第 2 条：红臂动的只有被判的那一样 —— 同一批键（骨名 + 帧号）与同一批产物。

        干净那一跑与红臂那一跑的 VMD 键表必须逐项相同（只有数值不同），否则"非有限值进了产物"这句话
        说的就不是这条缝。"""
        clean_vmd = [path for path in baked_products(self.clean_out) if path.endswith(".vmd")][0]
        red_vmd = [path for path in baked_products(self.red_out) if path.endswith(".vmd")][0]
        clean_keys = [(key["name"], key["frame"])
                      for key in fixture_bytes.vmd(fixture_bytes.read_bytes(clean_vmd))["bone_keys"]]
        red_keys = [(key["name"], key["frame"])
                    for key in fixture_bytes.vmd(fixture_bytes.read_bytes(red_vmd))["bone_keys"]]
        self.assertEqual(clean_keys, red_keys, "the red arm changed the key set (so it is not just a different number)")
        self.assertEqual([], vmd_non_finite_keys(clean_vmd))

# ------------------------------------------------------------------ 判据：相邻的洞（settling 的 max_of / 刚体系数的非有限值）

#: 票据 B 段登记的两个洞，形态不同、判据也不同：
#:   1. max_of 遇 NaN 会返回**另一个**操作数 ⇒ settling 三笔账里，一个 NaN 刚体后面跟着一颗有限刚体，
#:      读数就变成一个有限的数（非有限值于是不可见）。需要**两个实例**才看得见：一个实例时
#:      NaN 自己跟自己比还是 NaN。
#:   2. 刚体的摩擦/恢复/阻尼是「资产里的值直接交给 Bullet」的那一批，而报告对它们只有两条**比较**
#:      （被夹了吗 / 等于 0 吗）—— NaN 与任何数的比较都是假，于是既不点名、也没有说法。
CHAIN_BODY = "リンク0"        # chain-hang 的 mode 1 刚体（夹具自己让 4/5 个关节越界）
CHAIN_ANCHOR = "アンカー"      # chain-hang 的 mode 0 刚体（运动学；改它的系数不会把世界改发散）
NONFINITE_SETTLING_SOURCE = os.path.join(FIXTURES, "single-body-drop.pmx")
SETTLING_LINE = re.compile(r"settling .*max per-step displacement=(?P<value>\S+)")
COEFFICIENT_VERDICT = "is NOT finite"


def patched_fixture(name, source, patches):
    """夹具副本（原资产一个字不动）：patches = [(刚体名, 字段, 值)]，走 fixture_bytes 的唯一实现。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".pmx")
    data = fixture_bytes.patched_body_floats(fixture_bytes.read_bytes(source), patches)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def coefficient_probe(name, model):
    """跑一次 physics_probe（chain-hang 动作、2 帧）并把 --output 读回来。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = subprocess.run([cli_exe(), "physics_probe", "--model", model, "--motion",
                           os.path.join(FIXTURES, "chain-hang.vmd"), "--frames", "2", "--output", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600, cwd=ROOT)
    report = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            report = json.load(handle)
    return proc, report


def is_non_finite_reading(token):
    """settling 那一格印出来的是不是非有限值（%.9g 会印 nan / -nan(ind) / inf）。"""
    try:
        return not math.isfinite(float(token))
    except ValueError:
        return True   # -nan(ind) 这种印法 float() 解析不了，它本身就是非有限的证据


def two_instance_settling(name, model):
    """两个实例（offset 3,0,0）+ 预滚，读 settling 那一行（那是 max_of 累加出来的读数）。"""
    proc = subprocess.run([cli_exe(), "physics_probe", "--model", model, "--model2",
                           NONFINITE_SETTLING_SOURCE, "--model2_offset", "3,0,0", "--frames", "2"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600, cwd=ROOT)
    match = SETTLING_LINE.search(text_of(proc))
    return proc, (match.group("value") if match else None)


class TheSettlingReadingDoesNotEraseANonFiniteMeasurementTest(unittest.TestCase):
    """不变量：非有限的输入必须可见 —— 一个 NaN 刚体的位移不许被后面那颗有限刚体的读数顶掉。

    缝：把 mode 1 刚体「落下物」的静置**位置**写成 NaN（那颗刚体的位移因此是 NaN），两个实例同一个
    世界（第二个实例是干净夹具；offset 只是把它们分开）。判据读 settling 那一行的
    「max per-step displacement」：那是步进器对每一颗动态刚体逐个 max_of 累加出来的数。

    红臂 = 去掉 max_of 的那一句（NaN 留下来）= 回到三目表达式的行为；先红原文见
    .scratch/physics-structure/evidence/nonfinite-gates.md 第三节。
    """

    @classmethod
    def setUpClass(cls):
        cls.nan_model = patched_fixture("nan-position", NONFINITE_SETTLING_SOURCE,
                                        [(NONFINITE_BODY, "position[0]", float("nan"))])
        cls.nan_proc, cls.nan_value = two_instance_settling("settling-nan", cls.nan_model)
        cls.clean_proc, cls.clean_value = two_instance_settling("settling-clean",
                                                                NONFINITE_SETTLING_SOURCE)
        if cls.nan_value is None or cls.clean_value is None:
            raise AssertionError("cannot read the settling line:\n%s\n%s"
                                 % (text_of(cls.nan_proc)[:800], text_of(cls.clean_proc)[:800]))

    def test_the_seam_really_put_a_non_finite_body_in_the_world(self):
        text = text_of(self.nan_proc)
        self.assertIn("dynamic bodies=2", text, "the two instances each have one dynamic rigid body:\n" + text[:800])
        self.assertIn("physics produced non-finite body position values", text,
                      "the injection did not really put a non-finite rigid body into the world:\n" + text[:800])

    def test_a_non_finite_displacement_is_not_erased_by_the_next_finite_body(self):
        self.assertTrue(is_non_finite_reading(self.nan_value),
                        "the non-finite displacement was pushed out by the finite rigid body behind it (the reading came out as %r): %s"
                        % (self.nan_value, text_of(self.nan_proc)[:800]))

    def test_the_control_run_reads_a_finite_displacement(self):
        self.assertFalse(is_non_finite_reading(self.clean_value),
                         "the reading of the clean run must not be non-finite: %r" % (self.clean_value,))
        self.assertGreater(float(self.clean_value), 0.0,
                           "the clean run has to measure a real displacement: %r" % (self.clean_value,))

    def test_the_seam_did_not_turn_the_other_two_settling_readings_non_finite(self):
        """反证三问第 2 条：只有被判的那一格该变。缝只让一颗刚体的**位移**是 NaN；两个速度读数是
        别的量，本来就不是非有限的，不该跟着变。"""
        text = text_of(self.nan_proc)
        for field in ("max |linear velocity|", "max |angular velocity|"):
            match = re.search(re.escape(field) + r"=(?P<value>\S+)", text)
            self.assertIsNotNone(match, "cannot read %s: %s" % (field, text[:800]))
            self.assertFalse(is_non_finite_reading(match.group("value")),
                             "%s also became non-finite -- that means what moved is not the thing being judged: %r"
                             % (field, match.group("value")))


class TheRigidBodyCoefficientsAreNamedWhenTheyAreNotFiniteTest(unittest.TestCase):
    """不变量：非有限的输入必须**可见**（点名）。

    缝：夹具副本上把某个刚体系数（摩擦 / 恢复 / 线性阻尼）的 f32 写成 NaN。这四个系数今天只有两条
    判定，而两条都是比较（NaN 与任何数比都是假）—— 于是三个字段里没有一个会被点名，
    阻尼还会被说成「被 Bullet 夹到 NaN」（那是错的：夹取也是比较）。

    读数取自 the [WARN]（报告里 warnings 那一份）。damping 那一格刻意打在 **mode 0** 的刚体上：
    打在 mode 1 上会把世界改发散，而探针在发散那一支上会**提前返回**、把所有世界警戒都丢掉
    （见下面那条登记缺口）。
    """

    #: (报告里的字段名, PMX 里的字段名, 刚体名)：PMX 文件里线性阻尼那一段叫 move_damping，
    #: 而报告把它叫 linear_damping（两处名字都点出来，读的人不用猜）。
    CASES = (("friction", "friction", CHAIN_BODY),
             ("restitution", "restitution", CHAIN_BODY),
             ("linear_damping", "move_damping", CHAIN_ANCHOR))

    @classmethod
    def setUpClass(cls):
        cls.runs = {}
        for field, pmx_field, body in cls.CASES:
            model = patched_fixture("nonfinite-" + field, CHAIN,
                                    [(body, pmx_field + "[0]", float("nan"))])
            cls.runs[field] = (body, coefficient_probe("coefficient-" + field, model))
        cls.clean_proc, cls.clean_report = coefficient_probe("coefficient-clean", CHAIN)

    def test_each_non_finite_coefficient_is_named_with_its_field(self):
        for field, (body, (proc, _report)) in self.runs.items():
            text = text_of(proc)
            self.assertEqual(proc.returncode, 0, "this run should have finished as usual:\n" + text[:1200])
            lines = [row for row in text.splitlines() if COEFFICIENT_VERDICT in row]
            self.assertTrue(lines, "%s is NaN, yet not one sentence names it:\n%s" % (field, text[:1200]))
            line = lines[0]
            self.assertIn(field, line, "the naming does not say which field: %s" % line)
            self.assertIn(body, line, "the naming does not say which rigid body: %s" % line)

    def test_a_non_finite_damping_is_not_reported_as_a_bullet_clamp(self):
        text = text_of(self.runs["linear_damping"][1][0])
        self.assertNotIn("clamps it to nan", text,
                         "a non-finite value was described as clamped to NaN by Bullet -- clamping is a comparison too, so that statement is wrong:\n" + text[:1200])
        self.assertNotIn("clamps it to", text, "a non-finite damping must not take the clamping verdict:\n" + text[:1200])

    def test_the_clean_run_names_nothing(self):
        self.assertNotIn(COEFFICIENT_VERDICT, text_of(self.clean_proc),
                         "the clean run reports non-finite too -- that means this criterion is not triggered by the seam")

    def test_the_seam_only_moved_the_field_it_names(self):
        """反证三问第 2 条：改了一个字段，被改的读数只有那一格；其余读数逐位相同。"""
        changed = {"friction": "friction_effective", "restitution": "restitution_effective",
                   "linear_damping": "linear_damping_effective"}
        for field, (_body, (_proc, report)) in self.runs.items():
            self.assertIsNotNone(report, field)
            patched_by_index = {entry["index"]: entry for entry in report["rigid_bodies"]}
            for entry in self.clean_report["rigid_bodies"]:
                other = patched_by_index[entry["index"]]
                for key in ("linear_damping_effective", "angular_damping_effective", "friction_effective",
                            "restitution_effective", "mass", "mode", "initial_position"):
                    if key == changed[field]:
                        continue
                    self.assertEqual(entry[key], other[key],
                                     "%s: changed %s, and the %s of rigid body %s changed with it"
                                     % (field, field, entry["index"], key))

    def test_the_probe_drops_the_report_warnings_when_it_refuses_a_diverged_run(self):
        """★ 登记（本票不修，只点名）★：探针那条「body position 必须有限」的拒绝发生在把
        report.warnings 打进 log **之前**，所以一次发散的那跑里，上面那条点名（以及所有世界警戒）
        都不会出现在 stdout 上 —— 打在 mode 1 刚体上的 NaN 阻尼正好是这种情形。

        这条判据钉住的是**现状**：谁把 warnings 提前打印了，它会红 —— 那时把这条判据改成
        「发散那一跑也点名了原因」即可（那是更好的行为，只是不属于本票）。"""
        model = patched_fixture("nonfinite-damping-mode1", CHAIN,
                                [(CHAIN_BODY, "move_damping[0]", float("nan"))])
        proc, _report = coefficient_probe("coefficient-damping-mode1", model)
        text = text_of(proc)
        self.assertIn("physics produced non-finite body position values", text,
                      "the NaN damping on this rigid body was supposed to send the world diverging:\n" + text[:1200])
        self.assertNotIn("clamps it to", text, "the diverging branch must not produce a wrong statement:\n" + text[:1200])
        self.assertNotIn(COEFFICIENT_VERDICT, text,
                         "the probe now prints report.warnings into the log -- rewrite this criterion as a visible naming:\n"
                         + text[:1200])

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
STATE_FINGERPRINTS = ("world_sha256", "bone_sha256", "pose_sha256", "vertex_sha256")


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

    正控（状态查询前后帧号与那几批指纹不变）：状态查询走 `TimelineSession::frame_state()`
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
        for field in STATE_FINGERPRINTS:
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


# ------------------------------------------------------------------ 判据：审计正文不许被静默截断

#: 审计正文（报告里的 warnings / extreme_values）在 src/physics 这两处组装：文字由 format_text 拼。
#: 命中的形状 = 一个**栈上的定长数组** + 往它里面 snprintf/vsnprintf —— 超长的正文会被静默砍掉尾巴，
#: 读的人不会知道自己少了半句。
AUDIT_FILES = ("src/physics/bullet_physics_stepper.cpp", "src/physics/physics_probe_operator.cpp")
BUFFER_DECL = re.compile(r"\bchar\s+(\w+)\s*\[\s*(\d+)\s*\]")
WRITE_TOKENS = ("snprintf(", "vsnprintf(")
#: 命中判定看「这个栈数组所在那一行 ±N 行」：真实的写法是声明与写入各占一行。
AUDIT_WINDOW = 2

#: 「正文长到需要动态长度」的实证：clamp 这个合成场景里最长的一条正文今天有 **739** 字符
#: （旧写法是 768 的栈缓冲，只剩 29 字符余量）。上限只要被压到 739 以下，这条判据立刻红 ——
#: 这就是它要求的反证形状（票面：把上限压小必须红）。
LONG_AUDIT_MIN = 700
LONG_AUDIT_SCENE = "clamp"
LONG_AUDIT_FRAMES = 240


def capped_audit_buffers(pairs):
    """审计正文里还有没有「定长栈数组 + snprintf」这种会砍正文的写法。"""
    offenders = []
    for rel, text in pairs:
        _no_comments, code_only = lex_lines(text)
        for index, line in enumerate(code_only):
            if not BUFFER_DECL.search(line):
                continue
            window = range(max(0, index - AUDIT_WINDOW), min(len(code_only), index + AUDIT_WINDOW + 1))
            hit = None
            for near in window:
                for token in WRITE_TOKENS:
                    if token in code_only[near]:
                        hit = (token, near + 1)
                        break
                if hit is not None:
                    break
            if hit is not None:
                offenders.append("%s:%d the audit body went into a fixed-length stack array (%r on line %d):"
                                 "an over-long body has its tail silently cut" % (rel, index + 1, hit[0], hit[1]))
    return offenders


def audit_texts(name):
    """跑一次 clamp 合成场景，把产物 --output 里的审计正文读回来（warnings + extreme_values）。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = subprocess.run([cli_exe(), "physics_probe", "--synthetic", LONG_AUDIT_SCENE,
                           "--frames", str(LONG_AUDIT_FRAMES), "--bones", "0", "--output", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600, cwd=ROOT)
    texts = []
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        for key in ("warnings", "extreme_values"):
            texts.extend(data.get(key) or [])
    return proc, texts


class AuditTextIsNotTruncatedTest(unittest.TestCase):
    """审计正文的长短由内容决定，不由一个栈上的常量决定。

    正控（行为）：clamp 场景里最长的那条正文必须整条出来 —— 它的长度今天远在一个 768 的栈缓冲之上
    能看见的地方（739 字符），所以「上限压低」这件事会立刻被这一条抓住。

    形状（代码）：那两个组装审计正文的文件里，没有「定长栈数组 + snprintf/vsnprintf」。
    它的反证在内存副本上做（不动工作树）：把这种写法塞回真实文件的文本里，扫描器必须点名 文件:行。
    """

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.texts = audit_texts("audit-texts")
        if cls.proc.returncode != 0 or not cls.texts:
            raise AssertionError("the clamp scenario produced no audit body:\n%s\n%s"
                                 % (text_of(cls.proc), cls.proc.stderr))

    def test_the_longest_audit_body_comes_out_whole(self):
        longest = max(len(item) for item in self.texts)
        print("[T77] clamp scenario audit body: %d entries, longest %d chars (the lower bound of this criterion is %d)"
              % (len(self.texts), longest, LONG_AUDIT_MIN))
        self.assertGreaterEqual(longest, LONG_AUDIT_MIN,
                                "the longest audit body is only %d chars（下界 %d）：the body was cut by a fixed cap "
                                "（旧写法的上限是 768；after the cut a reader cannot see that half a sentence is missing）"
                                % (longest, LONG_AUDIT_MIN))

    def test_the_audit_path_has_no_fixed_size_buffer(self):
        pairs = load_pairs(ROOT, AUDIT_FILES)
        self.assertEqual(len(pairs), len(AUDIT_FILES), [rel for rel, _text in pairs])
        self.assertEqual(capped_audit_buffers(pairs), [],
                         "the audit body went back to a fixed-length stack array (an over-long entry would be silently cut)")

    def test_putting_a_fixed_size_buffer_back_is_red_and_names_the_line(self):
        pairs = load_pairs(ROOT, AUDIT_FILES)
        self.assertEqual(capped_audit_buffers(pairs), [],
                         "the control group (the untouched file) is already red: this criterion has no discriminating power")
        anchor = ('format_text("model %zu \'%s\' rigid body %d \'%s\'", '
                  "model_index, model.name.c_str(),")
        patched = patch_pairs(pairs, AUDIT_FILES[0], anchor,
                              "    char buffer[768];\n"
                              "    std::snprintf(buffer, sizeof(buffer), \"%s\", label.c_str());\n"
                              "    const std::string label = " + anchor)
        offenders = capped_audit_buffers(patched)
        self.assertTrue(any(o.startswith(AUDIT_FILES[0] + ":") and "fixed-length stack array" in o for o in offenders),
                        "putting the fixed-length stack array back into the real file did not go red: %r" % (offenders,))


# ------------------------------------------------------------------ 判据：dt 只有一个来源

#: 「这一次模拟的 dt」只许由 resolve_physics_inputs()（src/physics/physics_inputs.h）算出来：
#: 谁再自己写一遍 1/(frame_rate*N) 或 1/(30*N)，frame_rate != 30 的 profile 就会在两条路上给出两个时间。
#: 唯一的例外是那两处**定义**（physics_profile.cpp 的 step_seconds、physics_inputs.h 自己）。
DT_ENTRY_FILES = ("src/eval/skeleton_evaluator.cpp", "src/eval/dump_bones_operator.cpp",
                  "src/eval/eval_probe_operator.cpp", "src/export/export_abc_operator.cpp",
                  "src/bake/bake_operator.cpp", "src/gui/timeline.cpp",
                  "src/physics/physics_driver.h", "src/physics/physics_probe_operator.cpp")
DT_DIVISION = re.compile(r"1\.0?\s*/")


def hand_rolled_dt_offenders(pairs):
    offenders = []
    for rel, text in pairs:
        _no_comments, code_only = lex_lines(text)
        for index, line in enumerate(code_only):
            if "frame_rate" not in line and "substep" not in line:
                continue   # dt 的形状是 1/(frame_rate*N)：帧号->时刻那一类除法没有 N，不是它
            if DT_DIVISION.search(line):
                offenders.append("%s:%d computed dt itself again (dt may only be computed by resolve_physics_inputs()): %s"
                                 % (rel, index + 1, line.strip()))
    return offenders


class OneSourceForTheStepSecondsTest(unittest.TestCase):
    """一次模拟恰有一个 dt 来源（世界输入值对象）。形状判据 + 内存副本上的反证。"""

    def test_no_entry_point_computes_its_own_dt(self):
        pairs = load_pairs(ROOT, DT_ENTRY_FILES)
        self.assertEqual(len(pairs), len(DT_ENTRY_FILES), [rel for rel, _text in pairs])
        offenders = hand_rolled_dt_offenders(pairs)
        self.assertEqual(offenders, [],
                         "the entry point grew a second authority on time (a profile with another frame_rate diverges from the profile):\n"
                         + "\n".join(offenders))

    def test_putting_a_hand_rolled_dt_back_is_red_and_names_the_line(self):
        pairs = load_pairs(ROOT, DT_ENTRY_FILES)
        self.assertEqual(hand_rolled_dt_offenders(pairs), [],
                         "the control group (the untouched file) is already red: this criterion has no discriminating power")
        patched = patch_pairs(pairs, "src/physics/physics_driver.h",
                              "    result.step_seconds = config.inputs.step_seconds;",
                              "    result.step_seconds = 1.0 / (static_cast<double>(config.frame_rate) * "
                              "static_cast<double>(config.substeps));")
        offenders = hand_rolled_dt_offenders(patched)
        self.assertTrue(any(o.startswith("src/physics/physics_driver.h:") for o in offenders),
                        "computing dt back in itself did not go red: %r" % (offenders,))


# ------------------------------------------------------------------ 判据：mode-2 写回的位置偏差不许变坏

#: 读数走的是**今天已有的那条路**：eval_probe（它接受 --motion）在真资产上那条 check 的 detail
#: 与 --output 的 JSON（src/eval/eval_probe_operator.cpp 的 writeback 段）。不动 src/、
#: 不给 physics_probe 加 --motion、不加 --output 的字段。
WRITEBACK_FRAMES = 121                 # 0..120（票面那一段）
WRITEBACK_MODE1 = "physics"
WRITEBACK_MODE2 = "physics-and-bone"
#: 预算：今天实测 2.90830526 的 1.72 倍（理由写在下面那个类的文件头里）。
#: 重锚（隐式地面）：世界现在有一个 y=0 的静态平面，模型的尾巴（しっぽ１１/１２/１３）被它托住，
#: 于是这一跑的读数从 3.66832726 掉到 2.90830526（最坏那条骨从 しっぽ１３ 换成 左髪８）。
#: 预算必须跟着重锚，否则「已知更差的那一跑必须越预算」那半条失去分辨力：求解器迭代 1 那一跑
#: 从 12.0899952 掉到 6.32947324（< 7.0）⇒ 预算线今天越不过去。5.0 取在两个**实测**之间：
#: 换输入但不换物理的那一跑（--substeps 1）是 3.06729289（仍在预算内），已知更差的那一跑是
#: 6.32947324（越预算）—— 预算判的是「物理变坏了」，不是「输入变了」。
MODE2_BUDGET = 5.0
MODE1_BUDGET = 1.0e-4                  # 与 eval_probe 那条 check 自己的容许量同一个数
#: 正控的下界：读数必须真的是量级单位（不是噪声、也不是 0）。
MODE2_FLOOR = 1.0

DETAIL_MODE2 = re.compile(r"differs from the FK position in the report by up to ([0-9.eE+-]+)")


def require_real_scene():
    """真资产那一对（policy 模型 .dsh/tda/miku.pmx + 一次性现场动作 .dsh/tmp/bow.vmd）。

    定位/身份/skip 口径的**唯一实现**是 tests/test_76_physics_hang.py 的 require_scene()
    （policy 资产缺 = 红 + 取回途径；本模块的一次性现场文件缺 = 响亮 skip）—— 这里不重抄候选表。
    只补一句：**在 test_77 里**这条 skip 为什么不会把判据变静音。
    """
    import test_76_physics_hang as t76  # noqa: PLC0415（这个模块自己会补 tools/ 到 sys.path）
    try:
        return t76.require_scene(anchor=ROOT)
    except unittest.SkipTest as skip:
        raise unittest.SkipTest(
            "%s\n  在 test_77 里这条 skip 也不静音：本模块还有两条不依赖 .dsh/ 的臂"
            "（RewriteHandshakeTest 的样机 recount / TheStateQueryIsReadOnlyTest 的合成场景）"
            "that run on the same tree, and the shape of this criterion itself（两条来源互相追认、非零下界、"
            "对更差的输入必须变大/越预算）都还在。" % skip)


def writeback_probe(tag, profile, substeps, model, motion):
    """跑一次 eval_probe（0..120），把 (proc, 文本, --output 的 JSON) 交回。"""
    directory = os.path.join(TMP, "writeback-" + tag)
    os.makedirs(directory, exist_ok=True)
    out = os.path.join(directory, "eval_probe.json")
    if os.path.isfile(out):
        os.remove(out)
    argv = [cli_exe(), "eval_probe", "--model", model, "--motion", motion, "--start", "0",
            "--frames", str(WRITEBACK_FRAMES), "--profile", profile, "--substeps", str(substeps),
            "--output", out]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=900, cwd=ROOT)
    text = (proc.stdout or "") + (proc.stderr or "")
    data = None
    if os.path.isfile(out):
        with open(out, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, text, data


def worst_writeback_row(data, mode):
    """writeback 里那一模式最坏的一条（今天每条 bone 一行：mode / max_distance / max_rotation_delta）。"""
    rows = [row for row in data["writeback"] if row["mode"] == mode]
    if not rows:
        return None
    return max(rows, key=lambda row: row["max_distance"])


def printed_mode2(text):
    """detail 里那一串「... by up to X」的 X（打印的那一份）。"""
    hit = DETAIL_MODE2.search(text)
    return float(hit.group(1)) if hit else None


def weak_solver_profile(tag="iterations-1"):
    """stable 的副本，只把求解器迭代 10 -> 1（profile 校验允许的最小合法值）：已知更差的输入。"""
    os.makedirs(TMP, exist_ok=True)
    with open(os.path.join(ROOT, "profiles", "stable.json"), encoding="utf-8") as handle:
        document = json.load(handle)
    document["solver"]["iterations"] = 1
    path = os.path.join(TMP, tag + ".json")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return path


class Mode2WritebackPositionFenceTest(unittest.TestCase):
    """★ 判据 ★：mode-2（physics-and-bone）写回的位置偏差 —— 可测、可读、**不许变坏**。

    这是原 T01 不变量表里「mode-2 偏差可测且不许变坏」还缺的那半条：角度那一半由
    tests/test_79_physics_long_range.py 的长程围栏看着，位置这一半今天只有「可读」、没有围栏
    （eval_probe 的 writeback 段对 mode-2 的位置只报不判 —— 拿 0 去判它等于把两种模式的语义混为一谈）。

    为什么它**必然**不是 0：mode 2 按 saba 的 DynamicAndBoneMergeMotionState::ReflectGlobalTransform
    只把**旋转**写进骨骼，位置由求值从「物理旋转后的父链」求（父骨世界 × 自己的局部平移），而报告里那份
    是这一帧发布的 FK 位置 —— 两者分开是语义，不是误差。所以这条判据是**回归围栏**：把今天实测的数
    记下来、留出余量，涨上去就红；它挡的是「漂移变坏」，不是「今天必须为 0」。

    今天实测（本模块自己打印；命令 = eval_probe --model <miku> --motion <bow.vmd> --start 0
    --frames 121 --profile stable --substeps 2 --output <json>，一跑约 0.5 秒）：

        mode-2 最坏 2.90830526 单位 @左髪８（34 条 physics-and-bone 里）
        mode-1 最坏 0（判据那一半，仍 <= 1e-4）
        同一口径 --substeps 1               -> 3.06729289（更大，仍在预算内）
        同一口径 求解器迭代 10 -> 1         -> 6.32947324（越预算）
        两者叠加（迭代 1 + --substeps 1）   -> 6.79194673 @右髪６（一次性实验，读数与命令在回报里）

    重锚（隐式地面）：世界现在有一个 y=0 的静态平面（不在任何 PMX 里，见
    physics/bullet_physics_stepper.cpp 的 build_ground），这个模型的尾巴在静置/摆动姿态下会垂到 y<0，
    地面把它托住 —— 于是这条读数整体变小、最坏那条骨从 しっぽ１３ 换成 左髪８。上面那四个数就是
    重锚后的实测（重锚前的同一组：3.66832726 @しっぽ１３ / 5.88735123 / 12.0899952 / 112.377685）。

    预算 5.0 单位的理由：它是**两个实测之间**的那条线 —— 换输入但不换物理的那一跑（--substeps 1）
    是 3.06729289（必须留在预算内），已知更差的那一跑（求解器迭代 1）是 6.32947324（必须越过去）；
    5.0 同时是基线 2.90830526 的 1.72 倍。这条围栏抓的是量级回归（弱求解器那种 6 上下），
    不是几十个百分点的正常摆动（位置差跟着物理整体量级一起摆）。

    红臂（反证三问）：
      * 用例内（三跑约 1.5 秒）：求解器迭代 1 那一跑必须**越过预算**（仪器真的把更差的输入读成红的 ⇒
        这条围栏不空转），--substeps 1 那一跑必须**严格大于**基线（方向也对，而它仍在预算内 ⇒
        这条围栏判的是「物理变坏了」，不是「输入变了」）；
      * 一次性实验：迭代 1 再叠 --substeps 1 = 6.79194673（继续涨，见回报）。
    """

    @classmethod
    def setUpClass(cls):
        cls.model, cls.motion = require_real_scene()
        cls.base_proc, cls.base_text, cls.base = writeback_probe("base", "stable", 2, cls.model, cls.motion)
        if cls.base_proc.returncode != 0 or cls.base is None:
            raise AssertionError("eval_probe (the baseline run) is not green on the real asset:\n%s" % cls.base_text)
        cls.base_mode2 = worst_writeback_row(cls.base, WRITEBACK_MODE2)
        cls.base_mode1 = worst_writeback_row(cls.base, WRITEBACK_MODE1)
        cls.coarse_proc, cls.coarse_text, cls.coarse = writeback_probe(
            "substeps-1", "stable", 1, cls.model, cls.motion)
        cls.coarse_mode2 = worst_writeback_row(cls.coarse, WRITEBACK_MODE2)
        weak = weak_solver_profile()
        cls.weak_proc, cls.weak_text, cls.weak = writeback_probe("weak", weak, 2, cls.model, cls.motion)
        cls.weak_mode2 = worst_writeback_row(cls.weak, WRITEBACK_MODE2)

    def test_the_reading_is_produced_twice_and_is_not_zero(self):
        """★ 正控 ★：正常那一跑真跑出那个数 —— 而且它不是 0（否则这条围栏是空的）。"""
        self.assertIsNotNone(self.base_mode2, self.base_text[-800:])
        value = self.base_mode2["max_distance"]
        self.assertGreater(value, MODE2_FLOOR,
                           "the mode-2 position difference reads %.9g (<= lower bound %.1f) => this reading did not measure that chain: %r"
                           % (value, MODE2_FLOOR, self.base_mode2))
        # 两条来源互相追认：打印的那一串（check 的 detail）与 JSON 里最坏的那一条必须是同一个数。
        printed = printed_mode2(self.base_text)
        self.assertIsNotNone(printed, "the detail does not carry that run of mode-2 numbers:\n%s" % self.base_text[-800:])
        self.assertAlmostEqual(printed, value, delta=1e-9 * max(1.0, value),
                               msg="the mode-2 number in the detail and in the JSON differ: %r vs %r" % (printed, value))
        # 判据那一半（mode-1）仍然是干净的：这条围栏不许把两种模式混起来。
        self.assertLessEqual(self.base_mode1["max_distance"], MODE1_BUDGET, self.base_mode1)
        rows = [row for row in self.base["writeback"] if row["mode"] == WRITEBACK_MODE2]
        print("[T77] mode-2 位置差 %.9g @%s (%d physics-and-bone rows; worst mode-1 %.3g)"
              % (value, self.base_mode2["bone"], len(rows), self.base_mode1["max_distance"]))

    def test_the_mode2_position_deviation_stays_within_the_budget(self):
        """★ 判据 ★：今天的那个数留在预算内（涨上去就红 —— 理由是文件头里的 1.72 倍）。"""
        value = self.base_mode2["max_distance"]
        print("[T77] 预算 %.1f 单位，今天 %.9g (%.2f times the margin)"
              % (MODE2_BUDGET, value, MODE2_BUDGET / value))
        self.assertLessEqual(value, MODE2_BUDGET,
                             "mode-2 的位置差涨到 %.9g，越过预算 %.1f（今天基线那一跑是 2.90830526）："
                             "真资产上 mode-2 的漂移变坏了；下面那条仪器自证里的越界读数就是它变坏的样子"
                             % (value, MODE2_BUDGET))

    def test_a_known_worse_input_reads_worse_and_goes_over_the_budget(self):
        """★ 仪器自证（便宜的红臂）★：同一口径换已知更差的输入，读数必须跟着坏。

        * --substeps 1（profile 允许的合法值）：必须**严格大于**基线 —— 证明这条读数会动、
          而且动在正确的方向上（它仍在预算内：这条围栏判的是物理变坏，不是输入变了）；
        * 求解器迭代 10 -> 1：必须**越过预算** —— 证明 5.0 那条线真的能被越过去（围栏不空转）。
        """
        base = self.base_mode2["max_distance"]
        coarse = self.coarse_mode2["max_distance"]
        weak = self.weak_mode2["max_distance"]
        print("[T77] mode-2 位置差：基线 %.9g | --substeps 1 %.9g | iteration 1 %.9g (budget %.1f)"
              % (base, coarse, weak, MODE2_BUDGET))
        self.assertEqual(0, self.coarse_proc.returncode, self.coarse_text[-800:])
        self.assertGreater(coarse, base,
                           "the --substeps 1 run (known worse) did not read a larger mode-2 position difference: %.9g vs %.9g"
                           % (coarse, base))
        self.assertEqual(0, self.weak_proc.returncode, self.weak_text[-800:])
        self.assertGreater(weak, MODE2_BUDGET,
                           "求解器迭代 1 那一跑只有 %.9g（预算 %.1f）⇒ 这条预算线今天越不过去"
                           "（要么预算松得没边，要么读数没跟上）" % (weak, MODE2_BUDGET))
        self.assertAlmostEqual(printed_mode2(self.weak_text), weak, delta=1e-9 * max(1.0, weak),
                               msg="the detail and the JSON disagree again in those two runs")



# ------------------------------------------------------------------ 判据：同一个 profile 在四个入口给出同一个 N

#: 「同一个具名 profile ⇒ 同一个离散化」：不给 --substeps 时，N 必须是**profile 自己的默认**
#: （profiles/stable.json 的 notes 自己写着「换了 --substeps 就不要指望与 stable 的逐帧结果一致」，
#: 所以 N 是 profile 的一部分，不是各入口自己的常量）。
#:
#: 拿 stock stable（默认 2）判不出这条：谁写死 2，看起来都是对的 —— GUI 就写死过 2，而
#: dump_bones 写死的是 1。所以这条判据的探针 profile **默认值刻意不等于 2**（default=4，
#: allowed 仍是 [1, 2, 4]）：任何入口自己写一个常量都会当场分岔。正控是同一份 profile 加
#: --substeps 2 —— 显式给的值必须仍然赢（否则这条判据读的就不是这一次运行的 N，而是别的东西）。
SUBSTEPS_PROBE_DEFAULT = 4
SUBSTEPS_PROBE_EXPLICIT = 2
SUBSTEPS_PROBE_FRAMES = 5
SUBSTEPS_PROBE_DIR = os.path.join(TMP, "substeps-probe")
SUBSTEPS_PROBE_PROFILE = os.path.join(SUBSTEPS_PROBE_DIR, "profiles", "sub4.json")


def substeps_probe_profile():
    """把 profiles/stable.json 拷一份、**只**把 substeps.default 改成 4：allowed 与别的字段一个都不动。"""
    os.makedirs(os.path.dirname(SUBSTEPS_PROBE_PROFILE), exist_ok=True)
    with open(os.path.join(ROOT, "profiles", "stable.json"), encoding="utf-8") as handle:
        document = json.load(handle)
    document["substeps"]["default"] = SUBSTEPS_PROBE_DEFAULT
    with open(SUBSTEPS_PROBE_PROFILE, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return SUBSTEPS_PROBE_PROFILE


def substeps_probe_cli(name, *argv):
    """跑一次 CLI 入口（这一节自己的一份：模块里已有的 probe_cli 是 physics_probe 专用的形状）。"""
    return subprocess.run([cli_exe(), name, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=900, cwd=ROOT)


def probe_gui_dump(name, *argv):
    path = os.path.join(SUBSTEPS_PROBE_DIR, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_gui("timeline_dump", "--output", path, "--model", MODEL, "--motion", MOTION,
                   "--scrub", "0,1", *argv)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def entry_substeps(profile, substeps=None, tag="probe"):
    """跑一遍**每一个**入口，把各入口自己写下来的那格 N 读回来：{入口: N}。

    读的都是机读字段（不是我们从日志里猜的）：
      * dump_bones    -> the "N substep(s)"
      * bake          -> <output-dir>/manifest.json 的 physics.substeps
      * export_abc    -> --manifest physics.substeps
      * physics_probe -> --output JSON 的 run.substeps
      * eval_probe    -> --output JSON 的 run.substeps
      * GUI 时间轴    -> timeline_dump JSON 的 substeps
    """
    os.makedirs(SUBSTEPS_PROBE_DIR, exist_ok=True)
    extra = ["--substeps", str(substeps)] if substeps is not None else []
    frames = str(SUBSTEPS_PROBE_FRAMES - 1)
    got, failures = {}, []

    def record(entry, proc, value, where):
        if proc.returncode != 0:
            failures.append("%s（%s) rc=%d:\n%s" % (entry, where, proc.returncode, text_of(proc)[-800:]))
            return
        if value is None:
            failures.append("%s（%s) does not write N into %s" % (entry, where, where))
            return
        got[entry] = value

    proc = substeps_probe_cli("dump_bones", "--model", MODEL, "--motion", MOTION, "--start", "0", "--end", frames,
                     "--profile", profile, "--output", os.path.join(SUBSTEPS_PROBE_DIR, tag + "-dump.jsonl"),
                     *extra)
    match = re.search(r"(\d+) substep\(s\)", text_of(proc))
    record("dump_bones", proc, int(match.group(1)) if match else None, "the 'N substep(s)'")

    bake_dir = os.path.join(SUBSTEPS_PROBE_DIR, tag + "-bake")
    proc = substeps_probe_cli("bake", "--model", MODEL, "--motion", MOTION, "--start", "0", "--end", frames,
                     "--output-dir", bake_dir, "--profile", profile, *extra)
    manifest = os.path.join(bake_dir, "manifest.json")
    record("bake", proc, read_json(manifest)["physics"]["substeps"] if os.path.isfile(manifest) else None,
           "manifest.json 的 physics.substeps")

    abc_manifest = os.path.join(SUBSTEPS_PROBE_DIR, tag + "-abc.manifest.json")
    proc = substeps_probe_cli("export_abc", "--model", MODEL, "--motion", MOTION, "--start", "0", "--end", frames,
                     "--profile", profile, "--output", os.path.join(SUBSTEPS_PROBE_DIR, tag + "-abc.abc"),
                     "--manifest", abc_manifest, *extra)
    record("export_abc", proc, read_json(abc_manifest)["physics"]["substeps"] if os.path.isfile(abc_manifest) else None,
           "--manifest 的 physics.substeps")

    probe_json = os.path.join(SUBSTEPS_PROBE_DIR, tag + "-physics-probe.json")
    proc = substeps_probe_cli("physics_probe", "--synthetic", "chain-clean", "--frames", str(SUBSTEPS_PROBE_FRAMES),
                     "--profile", profile, "--output", probe_json, *extra)
    record("physics_probe", proc, read_json(probe_json)["run"]["substeps"] if os.path.isfile(probe_json) else None,
           "--output 的 run.substeps")

    eval_json = os.path.join(SUBSTEPS_PROBE_DIR, tag + "-eval-probe.json")
    proc = substeps_probe_cli("eval_probe", "--model", MODEL, "--motion", MOTION, "--frames", str(SUBSTEPS_PROBE_FRAMES),
                     "--profile", profile, "--output", eval_json, *extra)
    record("eval_probe", proc, read_json(eval_json)["run"]["substeps"] if os.path.isfile(eval_json) else None,
           "--output 的 run.substeps")

    proc, data = probe_gui_dump(tag + "-timeline", "--profile", profile, *extra)
    record("gui-timeline", proc, data.get("substeps") if data else None, "timeline_dump 的 substeps")

    if failures:
        raise AssertionError("these entry points give no N (so one profile and one discretisation cannot be judged):\n  "
                             + "\n  ".join(failures))
    return got


class OneProfileOneSubstepCountAtEveryEntryTest(unittest.TestCase):
    """★ 判据 ★：同一个具名 profile 在所有入口给出同一个 N（不给 --substeps 时 = profile 的默认）。

    症状：dump_bones 把默认写成 1 而 bake/GUI 用 2/4 —— 同一份 profile 走两个入口是两个物理
    离散化，于是「用 dump_bones 当烘焙的真值来对账」这条工作方式今天就是错的。
    """

    @classmethod
    def setUpClass(cls):
        cls.profile = substeps_probe_profile()
        cls.default_runs = entry_substeps(cls.profile, None, "default")
        cls.explicit_runs = entry_substeps(cls.profile, SUBSTEPS_PROBE_EXPLICIT, "explicit")
        print("[T77] 子步默认值探针（profile 默认 %d，allowed [1, 2, 4]）：不给 --substeps %s；"
              "--substeps %d %s"
              % (SUBSTEPS_PROBE_DEFAULT, sorted(cls.default_runs.items()),
                 SUBSTEPS_PROBE_EXPLICIT, sorted(cls.explicit_runs.items())))

    def test_no_entry_has_its_own_substep_default(self):
        wrong = {entry: value for entry, value in self.default_runs.items()
                 if value != SUBSTEPS_PROBE_DEFAULT}
        self.assertEqual(wrong, {},
                         "这些入口没有采纳 profile 自己的默认 N=%d，而是用了自己的常量 %s："
                         "同一份 profile 于是在入口之间是两个离散化（profiles/stable.json 的 notes "
                         "自己写着换了 N 就不要指望逐帧一致）"
                         % (SUBSTEPS_PROBE_DEFAULT, wrong))

    def test_every_entry_agrees_on_the_same_n(self):
        values = sorted(set(self.default_runs.values()))
        self.assertEqual(values, [SUBSTEPS_PROBE_DEFAULT],
                         "the N differs across entry points: %s" % sorted(self.default_runs.items()))

    def test_an_explicit_substeps_still_wins_at_every_entry(self):
        """正控：显式给的值必须仍然赢 —— 否则上面那条判的就不是「这一次运行的 N」。"""
        wrong = {entry: value for entry, value in self.explicit_runs.items()
                 if value != SUBSTEPS_PROBE_EXPLICIT}
        self.assertEqual(wrong, {},
                         "the explicit --substeps %d does not take effect on these entry points (what was read is not this run N): %s"
                         % (SUBSTEPS_PROBE_EXPLICIT, wrong))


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
    """★ 判据 ★：重建世界看的是**世界输入水印**，不是帧号。

    缝的形状（`--inject_input_change`，见 src/physics/physics_probe_operator.cpp 的 InputChangeInjector）：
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
    在下面的 TheRebuildRuleIsWrittenOnTheWorldInputsTest）。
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
        """★ 判据 ★：同一帧号、同一输入、世界一步都没走 ⇒ 不重建（「同一帧再来一次」不是回溯）。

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
        """★ 判据 ★：同一帧号换一处世界输入 ⇒ **必须**重建，而且轨迹真的跟着变。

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
        """★ 判据 ★：另外两处输入（N 与 profile 身份）各自也必须触发重建（水印前后不同）。"""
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
        """★ 判据 ★：拼错的 mode、跑不到那一帧、以及「点了名却没有人用」的帧号都必须点名拒绝。"""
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


#: begin_frame 的「要不要重建世界」那一段（形状判据与上面那条行为判据互补）。
STEPPER_SOURCE = "src/physics/bullet_physics_stepper.cpp"
BEGIN_FRAME_START = "void BulletPhysicsStepper::begin_frame(Scene& scene, FrameIndex frame) {"
BEGIN_FRAME_END = "void BulletPhysicsStepper::substep(Scene& scene, const PhysicsStepContext& context) {"
#: 「只看帧号」的写法：它把「同一帧再来一次」当成回溯。
FRAME_ONLY_ANCHOR = "frame < impl_->last_frame"


def begin_frame_body(pairs):
    text = dict(pairs)[STEPPER_SOURCE]
    start = text.find(BEGIN_FRAME_START)
    end = text.find(BEGIN_FRAME_END)
    if start < 0 or end <= start:
        raise AssertionError("cannot find the begin_frame passage in %s (the criterion has come adrift from the code)" % STEPPER_SOURCE)
    return text[start:end]


def frame_only_rebuild_offenders(pairs):
    """重建判据里必须**同时**看得见世界输入水印与「帧号只判严格回溯」这两件事。"""
    body = begin_frame_body(pairs)
    problems = []
    if "built_digest" not in body or "current_world_digest" not in body:
        problems.append("%s 的 begin_frame 里看不见世界输入水印（built_digest / current_world_digest）："
                        "重建又回到「只看帧号」那一条判据上了" % STEPPER_SOURCE)
    if "frame <= impl_->last_frame" in body:
        problems.append("%s 的 begin_frame 又把「帧号相等」当成回溯（frame <= impl_->last_frame）："
                        "同一帧号换输入会被静默吃掉" % STEPPER_SOURCE)
    if FRAME_ONLY_ANCHOR not in body:
        problems.append("%s 的 begin_frame 里没有严格的时间回溯判据（%r）" % (STEPPER_SOURCE, FRAME_ONLY_ANCHOR))
    return problems


class TheRebuildRuleIsWrittenOnTheWorldInputsTest(unittest.TestCase):
    """形状那一半：重建判据的**源码文本**里必须有世界输入水印，且帧号只判严格回溯。

    为什么两条都要：行为判据（上面那个类）要在 CLI 上跑；这条把「改回只看帧号」这件事变成一条
    **可重放**的红臂（在真实文件的文本上做，不动工作树），两者互为对方的见证。
    """

    def test_the_rebuild_rule_reads_the_world_input_digest(self):
        pairs = load_pairs(ROOT, (STEPPER_SOURCE,))
        self.assertEqual(len(pairs), 1, [rel for rel, _t in pairs])
        offenders = frame_only_rebuild_offenders(pairs)
        self.assertEqual(offenders, [], "begin_frame 的重建判据不是「世界输入」：\n" + "\n".join(offenders))

    def test_writing_the_frame_number_only_rule_back_is_red_and_names_the_line(self):
        pairs = load_pairs(ROOT, (STEPPER_SOURCE,))
        self.assertEqual(frame_only_rebuild_offenders(pairs), [],
                         "the control group (the untouched file) is already red: this criterion has no discriminating power")
        patched = patch_pairs(pairs, STEPPER_SOURCE, FRAME_ONLY_ANCHOR, "frame <= impl_->last_frame")
        offenders = frame_only_rebuild_offenders(patched)
        self.assertTrue(any("帧号相等" in item for item in offenders),
                        "把「只看帧号」放回 begin_frame 却没红：%r" % (offenders,))

# ------------------------------------------------------------------ 判据：隐式地面（世界里有、资产里没有）

#: 世界建起来的时候就有**一个**地面：y = 0 的静态平面（参考实现 .dsh/vendor/saba/.../MMDPhysics.cpp:84-98）。
#: 它不在任何 PMX 里、不属于任何实例、也不在 profile 里 —— 所以它必须**被点名**（否则读报告的人看到
#: 「刚体停在半空中 / 没掉下去」就找不到出处），而且它必须真的接得住：参考实现把它登记成「不参与
#: group/mask 过滤」。那条豁免在我们这边**是必需的**，不是抄来的仪式：合成场景 collision-demo 的两个球
#: 掩码 0x0002（只与 group 1 碰），而地面按 Bullet 给静态体的默认拿到 group=StaticFilter(2)、
#: mask=AllFilter^StaticFilter（第 1 位被清掉）—— 照 PMX 那套双向判定，「球 ↔ 地面」这一对本来**不会**碰
#: （球的 group 也是 2）。谁把豁免去掉，这两个球立刻掉穿：改动前 / 去豁免实测 p1.y = -6181.411620。
GROUND_SCENE = "collision-demo"          # 掩码把地面排除的那两个球（唯一能分辨「豁免在不在」的合成场景）
GROUND_SCENES = ("three-modes", "clamp", "extremes", "chain-clean", "pendulum-static", "collision-demo")
GROUND_FRAMES = 240                      # 与字节墙同一段（不是新造的一段）
BALL_REST_HEIGHT = 0.2                   # 球的**形状半径**：physics_probe_operator.cpp 的 make_body(..., Vec3{0.2f,
                                         # 0, 0}, ...) —— 期望值是场景自己写死的那个半径，不是物理算出来的
#: ε 的量级与理由（判「掉穿」，不判「接触解算的第几位」）：
#:   * 今天实测的最坏值是 **+0.2**（= 球半径；静止刚体正正停在半径高度上，穿透是 0），所以 -ε 这一侧本来
#:     就没有"实测值剩下的余量"可依；
#:   * 0.05 单位 ≈ 4 毫米（MMD 里约 8 厘米/单位），是**一次 60Hz 自由落体的位移**（profile stable 的重力
#:     98 单位/秒²、dt = 1/(30*2) ⇒ 0.0136）的 3.7 倍：一个刚体在「被接住的那一步」最多沉下这么多；
#:   * 它同时是最矮的刚体（球半径 0.2）的四分之一 —— 而掉穿是这个数的几十倍（collision-demo 实测 240 帧
#:     沉 6181 个单位），所以这条闸门分得开「接触解算」与「没有地面」。
GROUND_EPS = 0.05
GROUND_BAND = 1.0                        # 「真的被地面接过」的带宽：min y <= 1.0 才算「下来过」
GROUND_REAL_FRAMES = 300
GROUND_RED_ARM_Y = -1.0
NO_GROUND_ENV = "MMDM_PHYSICS_NO_GROUND"


def ground_probe(tag, scene=None, model=None, frames=GROUND_FRAMES, no_ground=False):
    """跑一次 physics_probe（合成场景或真资产）并把 (proc, --output 的 JSON) 交回。

    no_ground=True 时把反证开关（$MMDM_PHYSICS_NO_GROUND=1）只交给这一次子进程：世界真的会少一个 body，
    而且它自己点名（见那条 WARN 与 implicit_ground.present=false）。
    """
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "ground-" + tag + ".json")
    if os.path.isfile(path):
        os.remove(path)
    argv = [cli_exe(), "physics_probe"]
    argv += ["--synthetic", scene] if scene is not None else ["--model", model]
    argv += ["--frames", str(frames), "--bones", "0", "--output", path]
    env = dict(os.environ)
    env.pop(NO_GROUND_ENV, None)
    if no_ground:
        env[NO_GROUND_ENV] = "1"
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=900, cwd=ROOT, env=env)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def body_ys(data):
    """每个刚体的 y 轨迹：按 rigid_bodies 的下标对齐 frames[i].bodies[j]。"""
    return [[frame["bodies"][j][1] for frame in data["frames"] if j < len(frame["bodies"])]
            for j in range(len(data["rigid_bodies"]))]


def dynamic_indices(data):
    """模式 1/2（physics / physics-and-bone）的刚体下标：只有它们会被重力推着走。"""
    return [j for j, body in enumerate(data["rigid_bodies"]) if body["mode"] in ("physics", "physics-and-bone")]


def plain_filter_blocks(ground, body, group):
    """照 PMX 那套**双向** group/mask 判定，这一对本来会不会碰（False = 本来不碰）。

    与 Bullet 的 btHashedOverlappingPairCache::needsBroadphaseCollision 同形：
    (组0 & 掩码1) != 0 且 (组1 & 掩码0) != 0。地面的那两个数按 Bullet 的写法可能是负的短整数
    （AllFilter 那一支），Python 的位运算与 C++ 的两补数语义一致，所以这里直接算。
    """
    return bool(ground["collision_group"] & body["collision_mask"]) and \
        bool(group & ground["collision_mask"])


class TheImplicitGroundIsNamedAndCatchesTest(unittest.TestCase):
    """★ 判据 ★：世界里的那个隐式地面 —— 被点名（机读 + 审计正文两侧）+ 真的接得住 + 会停。

    四条（会红的那一面都在同一棵树里）：
      1. **被点名**：--output 的 implicit_ground 说有一个、平面是 y=0、豁免装上了；审计正文里那行也这么
         说；而且它**不在** rigid_bodies 里（那里恰好是各实例 rigid_body_count 之和）—— 这正是「隐式」
         这个词要表达的东西：世界里有、任何资产里都没有。
      2. **会停 / 不许穿透**（合成，掩码排除地面那两个球）：从 y=1 落到半径高度就不动了，任何一帧都
         不低于 -ε。前置那半条（照 PMX 判定本来碰不到地面）让「是豁免接住的」这句话在同一次运行里成立。
      3. **红臂**（同一读数、同一棵树里可复现）：$MMDM_PHYSICS_NO_GROUND=1 那一跑必须把上面的读数变红，
         并自己点名。
      4. **长跑**：六个合成场景 × 240 帧，任何模式 1/2 刚体 y >= -ε，而且至少有几个场景里真的有过
         「被地面接过」的刚体（否则这条闸门是空转的）。
    """

    @classmethod
    def setUpClass(cls):
        cls.runs = {}
        for scene in GROUND_SCENES:
            proc, data = ground_probe(scene, scene=scene)
            if proc.returncode != 0 or data is None:
                raise AssertionError("physics_probe --synthetic %s 失败：\n%s\n%s"
                                     % (scene, text_of(proc), proc.stderr))
            cls.runs[scene] = (proc, data)
        cls.red_proc, cls.red_data = ground_probe("red-arm", scene=GROUND_SCENE, no_ground=True)
        if cls.red_proc.returncode != 0 or cls.red_data is None:
            raise AssertionError("反证开关那一跑（%s=1）失败：\n%s\n%s"
                                 % (NO_GROUND_ENV, text_of(cls.red_proc), cls.red_proc.stderr))

    def test_the_world_s_ground_is_named_on_both_sides(self):
        proc, data = self.runs[GROUND_SCENE]
        ground = data["implicit_ground"]
        self.assertTrue(ground["present"], ground)
        self.assertAlmostEqual(ground["normal"][0], 0.0, delta=1e-12, msg=ground)
        self.assertAlmostEqual(ground["normal"][1], 1.0, delta=1e-12, msg=ground)
        self.assertAlmostEqual(ground["normal"][2], 0.0, delta=1e-12, msg=ground)
        self.assertAlmostEqual(ground["offset"], 0.0, delta=1e-12, msg=ground)
        self.assertTrue(ground["filter_exempt"], ground)
        blob = text_of(proc)
        self.assertIn("implicit ground", blob,
                      "the audit body does not carry the implicit-ground statement:\n%s" % blob[-1500:])
        self.assertIn("1 implicit ground", blob)
        self.assertIn("y=0 plane", blob)
        self.assertEqual(sum(instance["rigid_body_count"] for instance in data["instances"]),
                         len(data["rigid_bodies"]),
                         "rigid_bodies is no longer the sum of the per-instance rigid body counts ⇒ 世界里多了一个不属于任何资产的刚体，"
                         "and it is not named on its own in implicit_ground:%r" % (ground,))
        print("[T77] implicit ground: %r (that audit body line is in stdout;rigid_bodies=%d = 各实例之和）"
              % (ground, len(data["rigid_bodies"])))

    def test_a_body_whose_mask_excludes_the_ground_still_lands_on_it(self):
        _proc, data = self.runs[GROUND_SCENE]
        ground = data["implicit_ground"]
        ys = body_ys(data)
        modes = [body["mode"] for body in data["rigid_bodies"]]
        excluded = [j for j, body in enumerate(data["rigid_bodies"])
                    if not plain_filter_blocks(ground, body, 1 << body["collision_group"])]
        self.assertEqual(sorted(excluded), list(range(len(ys))),
                         "the rigid bodies of this scenario are not all of them the ones whose mask excludes the ground => this criterion cannot see whether the exemption is in place:"
                         "地面组/掩码 %r，各刚体 %r"
                         % ((ground["collision_group"], ground["collision_mask"]),
                            [(body["collision_group"], body["collision_mask"]) for body in data["rigid_bodies"]]))
        for j in range(len(ys)):
            self.assertIn(modes[j], ("physics", "physics-and-bone"), modes[j])
            # 前置那半条：它必须真的掉下来过。取的是**种世界时**的初始 y（预滚之前），不是第一帧 ——
            # profile stable 的预滚 20+200 步会把"落地"这件事整个做完，第一帧看到的就是停稳的样子。
            seeded = data["rigid_bodies"][j]["initial_position"][1]
            self.assertGreater(seeded - min(ys[j]), 0.5,
                               "rigid body #%d never actually fell (this criterion spins on nothing):初始 y=%.6f min=%.6f"
                               % (j, seeded, min(ys[j])))
            self.assertGreaterEqual(min(ys[j]), -GROUND_EPS,
                                    "rigid body #%d fell through the y=0 plane (min y = %.6f, epsilon = %.3f): the ground did not catch it"
                                    % (j, min(ys[j]), GROUND_EPS))
            self.assertAlmostEqual(ys[j][-1], BALL_REST_HEIGHT, delta=GROUND_EPS,
                                   msg="rigid body #%d did not come to rest at the shape radius %.3f (final y = %.6f)"
                                       % (j, BALL_REST_HEIGHT, ys[j][-1]))
            tail = ys[j][-30:]
            self.assertLessEqual(max(tail) - min(tail), 1e-6,
                                 "rigid body #%d is still moving over the last 30 frames (y changes %.9g) => that is not coming to rest"
                                 % (j, max(tail) - min(tail)))
        print("[T77] collision-demo: the masks of %d spheres exclude the ground（地面组/掩码 %r），and it still rests at y=%.6f (radius %.3f)"
              % (len(ys), (ground["collision_group"], ground["collision_mask"]), min(ys[0]), BALL_REST_HEIGHT))

    def test_removing_the_ground_makes_the_same_reading_red(self):
        ground = self.red_data["implicit_ground"]
        self.assertFalse(ground["present"], ground)
        blob = text_of(self.red_proc)
        self.assertIn(NO_GROUND_ENV, blob,
                      "the counter-evidence switch has to name itself (otherwise this run looks normal):\n%s" % blob[-1500:])
        self.assertIn("0 implicit ground", blob)
        source_ys = body_ys(self.runs[GROUND_SCENE][1])
        red_ys = body_ys(self.red_data)
        for j in range(len(red_ys)):
            self.assertLess(min(red_ys[j]), GROUND_RED_ARM_Y,
                            "with no ground at all rigid body #%d still came to rest (min y = %.6f) => this reading does not know about the ground"
                            % (j, min(red_ys[j])))
            self.assertGreater(abs(red_ys[j][-1] - BALL_REST_HEIGHT), GROUND_EPS,
                               "with no ground rigid body #%d still ends at the radius height (%.6f)" % (j, red_ys[j][-1]))
        print("[T77] red arm (%s=1): the same scenario min y %.6f -> %.6f (the criterion upper bound is %.1f)"
              % (NO_GROUND_ENV, min(map(min, source_ys)), min(map(min, red_ys)), GROUND_RED_ARM_Y))

    def test_no_synthetic_scene_drops_a_mode_1_or_2_body_below_the_plane(self):
        worst = (None, None, 0.0)
        grounded = []
        scenes = set()
        for scene, (_proc, data) in sorted(self.runs.items()):
            ys = body_ys(data)
            for j in dynamic_indices(data):
                low = min(ys[j])
                if worst[0] is None or low < worst[2]:
                    worst = (scene, j, low)
                if low <= GROUND_BAND:
                    grounded.append("%s#%d(%.6f)" % (scene, j, low))
                    scenes.add(scene)
            self.assertGreaterEqual(min(min(ys[j]) for j in dynamic_indices(data)), -GROUND_EPS,
                                    "%s: a mode 1/2 rigid body fell below the y=0 plane (epsilon = %.3f)" % (scene, GROUND_EPS))
        self.assertGreaterEqual(len(scenes), 3,
                                "%d scenarios only %d of them have a rigid body that really drops to y<=%.1f => this gate is almost spinning on nothing:%r"
                                % (len(self.runs), len(scenes), GROUND_BAND, grounded))
        print("[T77] synthetic scenario x%d y gate: worst y=%.6f（%s#%s，ε=%.3f）；rigid bodies that drop to y<=%.1f: %d:%s"
              % (len(self.runs), worst[2], worst[0], worst[1], GROUND_EPS, GROUND_BAND, len(grounded),
                 " ".join(grounded[:6])))


class TheRealAssetNeverDropsBelowThePlaneTest(unittest.TestCase):
    """★ 判据 ★：真资产（Tda 式ミク）不带动画跑 300 帧 —— 任何模式 1/2 刚体都不许沉到 y=0 平面以下。

    为什么这条在真资产上**非空转**：这个模型的尾巴（しっぽ１１/１２/１３）在静置姿态下会垂到 y < 0
    （改动前实测 min y = -1.618061），所以「有没有地面」在这条读数上是 1.6 个单位的差别 —— 不是第几位
    小数。同一条读数在反证开关那一跑上必须回到 -1 以下（红臂，同一棵树里跑）。
    """

    @classmethod
    def setUpClass(cls):
        cls.model, _motion = require_real_scene()
        cls.proc, cls.data = ground_probe("real", model=cls.model, frames=GROUND_REAL_FRAMES)
        cls.red_proc, cls.red_data = ground_probe("real-red", model=cls.model, frames=GROUND_REAL_FRAMES,
                                                  no_ground=True)
        for label, proc, data in (("the real-asset run", cls.proc, cls.data),
                                  ("the counter-evidence run of the real asset", cls.red_proc, cls.red_data)):
            if proc.returncode != 0 or data is None:
                raise AssertionError("%s 失败：\n%s\n%s" % (label, text_of(proc), proc.stderr))

    def test_every_mode_1_or_2_body_stays_above_the_plane(self):
        ys = body_ys(self.data)
        indices = dynamic_indices(self.data)
        self.assertGreater(len(indices), 20,
                           "this model has only %d mode 1/2 rigid bodies: that is not the chain being judged" % len(indices))
        caught = [(min(ys[j]), j) for j in indices if min(ys[j]) <= GROUND_BAND]
        self.assertGreaterEqual(len(caught), 1,
                                "no mode 1/2 rigid body drops to y<=%.1f => this gate is spinning on nothing (did the tail not hang down?)"
                                % GROUND_BAND)
        worst = min(min(ys[j]) for j in indices)
        for j in indices:
            self.assertGreaterEqual(min(ys[j]), -GROUND_EPS,
                                    "刚体 #%d '%s'（%s）sank below the y=0 plane: min y = %.6f (epsilon = %.3f)"
                                    % (j, self.data["rigid_bodies"][j]["name"],
                                       self.data["rigid_bodies"][j]["mode"], min(ys[j]), GROUND_EPS))
        print("[T77] real asset %d frames: %d mode 1/2 bodies in total, worst min y = %.6f, %d of them caught by the ground (deepest %s)"
              % (GROUND_REAL_FRAMES, len(indices), worst, len(caught),
                 self.data["rigid_bodies"][min(caught)[1]]["name"]))

    def test_without_the_ground_the_real_asset_falls_through(self):
        ys = body_ys(self.red_data)
        worst = min(min(ys[j]) for j in dynamic_indices(self.red_data))
        self.assertLess(worst, GROUND_RED_ARM_Y,
                        "with no ground the real asset worst min y = %.6f (it did not sink below %.1f) => the gate above will not go red"
                        % (worst, GROUND_RED_ARM_Y))
        print("[T77] real asset red arm (%s=1): worst min y = %.6f (the criterion upper bound is %.1f)"
              % (NO_GROUND_ENV, worst, GROUND_RED_ARM_Y))


# ------------------------------------------------------------------ 判据 A：probe 与 bake 是**同一个世界**
#
# 不变量（票 13 的 A）：只有一个世界驱动器；探针与烘焙是**同一个种子**。
# 读数：physics_probe --model … --motion … 的 --ground-truth 与 bake --ground-truth **逐行逐位**相同。
# 两份用的是同一套交换格式（逐帧 {"frame","bone","idx","m"} 的世界矩阵，与 dump_bones --format json 同形）。
# 为什么这不是同义反复：两次运行是两个进程、两个算子、两套入口参数（--frames 与 --end），
# 连起来它们的只有"世界怎么被种下去"这一件事 —— 探针带着姿态通道，于是预滚是 rest -> pose，
# 与 bake 逐位同一条路。
#
# 红臂（同一棵树里跑）：$MMDM_PHYSICS_NO_POSE_SEED=1 让**步进器**假装没有姿态通道（世界退回第二条
# 循环：预滚目标是建模静置态）。求值器照常发布姿态通道、--output 与 --ground-truth 照常写出完整的一批帧
# —— 于是红的是**世界**（同形状的两份数据、数字不同），不是**仪器**（探针没有数据可写）。
PROBE_WORLD_FRAMES = 121                 # 0..120，与墙里 dump/bake 的实资产那一段同一批帧
PROBE_WORLD_END = 120
PROBE_WORLD_PROFILE = "stable"
PROBE_WORLD_SUBSTEPS = 2
NO_POSE_SEED_ENV = "MMDM_PHYSICS_NO_POSE_SEED"


def probe_world_run(model, motion, no_pose_seed=False):
    """跑一次 physics_probe（带动作 + --ground-truth），交回 (proc, 文本, gt 行, --output 的 JSON)。"""
    directory = os.path.join(TMP, "probe-world-red" if no_pose_seed else "probe-world")
    os.makedirs(directory, exist_ok=True)
    truth = os.path.join(directory, "probe-gt.jsonl")
    out = os.path.join(directory, "probe.json")
    for path in (truth, out):
        if os.path.isfile(path):
            os.remove(path)
    argv = [cli_exe(), "physics_probe", "--model", model, "--motion", motion,
            "--start", "0", "--frames", str(PROBE_WORLD_FRAMES),
            "--profile", PROBE_WORLD_PROFILE, "--substeps", str(PROBE_WORLD_SUBSTEPS),
            "--output", out, "--ground-truth", truth]
    env = dict(os.environ)
    env.pop(NO_POSE_SEED_ENV, None)
    if no_pose_seed:
        env[NO_POSE_SEED_ENV] = "1"
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=900, cwd=ROOT, env=env)
    lines = None
    if os.path.isfile(truth):
        with open(truth, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    data = None
    if os.path.isfile(out):
        with open(out, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, text_of(proc), lines, data


def bake_world_truth(model, motion):
    """跑一次 bake --ground-truth（同一份模型/动作/profile/帧范围）并只交回那些行。"""
    directory = os.path.join(TMP, "bake-world")
    os.makedirs(directory, exist_ok=True)
    truth = os.path.join(directory, "bake-gt.jsonl")
    if os.path.isfile(truth):
        os.remove(truth)
    argv = [cli_exe(), "bake", "--model", model, "--motion", motion,
            "--start", "0", "--end", str(PROBE_WORLD_END),
            "--profile", PROBE_WORLD_PROFILE, "--substeps", str(PROBE_WORLD_SUBSTEPS),
            "--ground-truth", truth, "--output-dir", os.path.join(directory, "out")]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=900, cwd=ROOT)
    lines = None
    if os.path.isfile(truth):
        with open(truth, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    return proc, text_of(proc), lines


def frame_body_row(data, frame, index):
    """--output 的逐帧刚体位姿里那一行（帧号要真的在，否则这条正控是空的）。"""
    for row in data["frames"]:
        if row["frame"] == frame:
            if index >= len(row["bodies"]):
                raise AssertionError("帧 %d 只有 %d 个刚体样本，取不到 #%d"
                                     % (frame, len(row["bodies"]), index))
            return row["bodies"][index]
    raise AssertionError("%d 帧上没有刚体样本（采样的帧集变了？）" % frame)


class TheProbeAndTheBakeAreTheSameWorldTest(unittest.TestCase):
    """★ 判据 A ★：真资产 miku + bow.vmd 上，探针的逐帧刚体位姿与 bake --ground-truth 逐行逐位相同。"""

    @classmethod
    def setUpClass(cls):
        cls.model, cls.motion = require_real_scene()
        cls.bake_proc, cls.bake_text, cls.truth = bake_world_truth(cls.model, cls.motion)
        cls.proc, cls.text, cls.lines, cls.data = probe_world_run(cls.model, cls.motion)
        cls.red_proc, cls.red_text, cls.red_lines, cls.red_data = probe_world_run(
            cls.model, cls.motion, no_pose_seed=True)
        for label, proc, text, lines in (("physics_probe", cls.proc, cls.text, cls.lines),
                                         ("physics_probe 红臂", cls.red_proc, cls.red_text, cls.red_lines),
                                         ("bake", cls.bake_proc, cls.bake_text, cls.truth)):
            if proc.returncode != 0 or not lines:
                raise AssertionError("%s 失败（rc=%d，gt 行 %s）：\n%s\n%s"
                                     % (label, proc.returncode,
                                        "无" if lines is None else len(lines), text, proc.stderr))

    def test_the_probe_writes_the_same_bone_world_matrices_as_the_bake(self):
        self.assertEqual(len(self.lines), len(self.truth),
                         "两份交换格式的行数不同：probe %d 行，bake %d 行"
                         % (len(self.lines), len(self.truth)))
        differing = [i for i, (a, b) in enumerate(zip(self.lines, self.truth)) if a != b]
        self.assertEqual(differing, [],
                         "同一份模型/动作/profile/帧范围上，physics_probe --ground-truth 与 bake "
                         "--ground-truth 有 %d 行不同，第一条在第 %d 行：\n  probe: %s\n  bake : %s"
                         % (len(differing), differing[0] + 1 if differing else 0,
                            self.lines[differing[0]] if differing else "",
                            self.truth[differing[0]] if differing else ""))
        self.assertGreater(len(self.truth), PROBE_WORLD_FRAMES,
                           "交换格式只有 %d 行：这条判据在比两份几乎空的文件" % len(self.truth))
        print("[T77] 判据 A：探针与烘焙在 miku + bow.vmd 上写出同一份逐帧骨世界矩阵"
              "（%d 行，逐行逐位相同）" % len(self.truth))

    def test_putting_the_world_back_on_the_second_loop_is_red(self):
        self.assertNotEqual(self.red_lines, self.truth,
                            "反证开关 %s=1 之后探针的交换格式仍然与 bake 逐行相同 ⇒ 这条判据没有分辨力"
                            % NO_POSE_SEED_ENV)
        differing = [i for i, (a, b) in enumerate(zip(self.red_lines, self.truth)) if a != b]
        first = differing[0]
        self.assertGreater(len(differing), 100,
                           "红臂只让 %d 行不同（第一条在第 %d 行）—— 两个世界差得太小，"
                           "这条判据可能只在比最后一位小数" % (len(differing), first + 1))
        self.assertIn(NO_POSE_SEED_ENV, self.red_text,
                      "the red-arm run did not name which switch it set itself (a reader cannot tell that this run is the counter-evidence)")
        print("[T77] 判据 A 红臂（%s=1）：%d/%d 行不同，第一条在第 %d 行"
              % (NO_POSE_SEED_ENV, len(differing), len(self.truth), first + 1))
        print("        probe:%s" % self.red_lines[first][:200])
        print("        bake :%s" % self.truth[first][:200])

    def test_the_red_arm_moved_the_bodies_not_only_the_dump(self):
        for frame in (0, 60):
            self.assertNotEqual(frame_body_row(self.red_data, frame, 3),
                                frame_body_row(self.data, frame, 3),
                                "反证开关那一跑在帧 %d 上的刚体位姿与正控逐位相同："
                                "世界没有被换掉，只是落盘的那一份变了" % frame)
        self.assertEqual(self.data["run"]["frames"], PROBE_WORLD_FRAMES,
                         "探针报告的可见帧数与判据说的不是同一段：%r" % (self.data["run"],))
        print("[T77] criterion A red arm: the pose of rigid body #3 at frames 0 and 60 really changed the world (not only the copy that landed on disk)")

# ------------------------------------------------------------------ 判据 B：每一份 probe --output 都带格式身份
#
# 不变量（票 13 的 B）：探针的产物自带**格式身份**（schema + version）。读的人不必靠字段猜版本，
# 新旧两种读法也不必靠"有没有某个业务字段"来分辨：两个字段都在 = 新格式，两个都不在 = 旧格式。
#
# 形状判据钉住"以后不许再出没有身份的输出"：写 --output 的那一处必须**同时**写出两半 ——
# 少一半就红，并且点名少的是哪一半。红臂在真实文件的文本上做（内存副本，不动工作树）。
# 运行那一半另有两条：产物里的身份与源码里的常量必须**是同一个值**（两处不会漂），
# 以及"旧格式"这一读法真的能把一份缺身份的文件分辨出来（在内存里把两半摘掉）。
PROBE_REPORT_FILE = "src/physics/physics_probe_operator.cpp"
#: 写报告那一处的锚点。刻意**不**写引号/反斜杠：C++ 源码里那一行是 json += "\"operator\":\"physics_probe\""，
#: 锚点只认「同一行里同时有 json +=、operator、physics_probe」这三样。
PROBE_REPORT_ANCHOR = ("json +=", "operator", "physics_probe")
PROBE_IDENTITY_WINDOW = 12
PROBE_SCHEMA_PREFIX = "mmdm.physics.probe/"
PROBE_SCHEMA_CONST = re.compile(r'kProbeOutputSchema\s*=\s*"([^"]+)"')
PROBE_VERSION_CONST = re.compile(r"kProbeOutputVersion\s*=\s*(\d+)")


def probe_report_identity_offenders(pairs):
    """写 --output 的那一处必须同时写出 schema 与 version（少一半 = 没有身份）。"""
    offenders = []
    scanned = 0
    for rel, text in pairs:
        if rel != PROBE_REPORT_FILE:
            continue
        scanned += 1
        no_comments = lex_lines(text)[0]
        anchor = None
        for index, line in enumerate(no_comments):
            if all(token in line for token in PROBE_REPORT_ANCHOR):
                anchor = index
                break
        if anchor is None:
            offenders.append("%s 找不到探针写 --output 的那一处（锚点 %r 变了？）"
                             % (rel, " + ".join(PROBE_REPORT_ANCHOR)))
            continue
        window = no_comments[anchor:anchor + PROBE_IDENTITY_WINDOW + 1]
        # 判的是**身份常量**有没有被写进去，不是 "schema" 这个字面量：报告里 profile 那一段也有
        # schema/version（那是 profile 的身份），按字面量找会让"摘掉身份"那一跑照样绿。
        for field, constant in (("schema", "kProbeOutputSchema"), ("version", "kProbeOutputVersion")):
            if not any(constant in line and "json +=" in line for line in window):
                offenders.append("%s:%d 附近没有把 %s 写进报告（没有 %s）：探针 --output 的格式身份少了一半"
                                 % (rel, anchor + 1, field, constant))
    if not scanned:
        offenders.append("%s 不在扫描面上（判据扫了个空就是没分辨力）" % PROBE_REPORT_FILE)
    return offenders


def declared_probe_identity():
    """源码里声明的那一对身份常量（产物必须与它们逐字相同，否则两处会漂）。"""
    text = dict(load_pairs(ROOT, [PROBE_REPORT_FILE]))[PROBE_REPORT_FILE]
    schema = PROBE_SCHEMA_CONST.search(text)
    version = PROBE_VERSION_CONST.search(text)
    if schema is None or version is None:
        raise AssertionError("%s 里找不到 kProbeOutputSchema / kProbeOutputVersion 的声明"
                             % PROBE_REPORT_FILE)
    return schema.group(1), int(version.group(1))


def probe_identity_missing(data):
    """一份 probe --output 缺哪些身份字段：空 = 新格式；两个都缺 = 旧格式（这一个读法是确定的）。"""
    missing = []
    schema = data.get("schema")
    if not isinstance(schema, str) or not schema.startswith(PROBE_SCHEMA_PREFIX):
        missing.append("schema")
    version = data.get("version")
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        missing.append("version")
    return missing


def probe_output(tag, argv):
    """跑一次 physics_probe 并交回 (proc, --output 的 JSON)。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "identity-" + tag + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = subprocess.run([cli_exe(), "physics_probe", *argv, "--output", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=900, cwd=ROOT)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


class EveryProbeOutputCarriesItsFormatIdentityTest(unittest.TestCase):
    """★ 判据 B ★：探针的每一份 --output 都带格式身份，且源码里那一份与产物里那一份是同一个值。"""

    @classmethod
    def setUpClass(cls):
        cls.model, cls.motion = require_real_scene()
        cls.declared = declared_probe_identity()
        cls.runs = {}
        cls.runs["synthetic"] = probe_output(
            "synthetic", ["--synthetic", "chain-clean", "--frames", str(PROBE_FRAMES), "--bones", "0"])
        cls.runs["motion"] = probe_output(
            "motion", ["--model", cls.model, "--motion", cls.motion, "--start", "0", "--frames", "3",
                       "--profile", PROBE_WORLD_PROFILE, "--substeps", str(PROBE_WORLD_SUBSTEPS),
                       "--bones", "0"])
        cls.runs["seam"] = probe_output(
            "seam", ["--synthetic", "chain-clean", "--frames", str(PROBE_FRAMES),
                     "--inject_substep", "bad-range"])
        for label, (proc, data) in cls.runs.items():
            if proc.returncode != 0 or data is None:
                raise AssertionError("physics_probe（%s 那一跑）失败：\n%s\n%s"
                                     % (label, text_of(proc), proc.stderr))

    def test_every_output_has_both_halves(self):
        for label, (_proc, data) in self.runs.items():
            self.assertEqual(probe_identity_missing(data), [],
                             "physics_probe 的 %s 那一跑没有格式身份（缺 %r）：\n%s"
                             % (label, probe_identity_missing(data), json.dumps(data, ensure_ascii=False)[:400]))
        print("[T77] 判据 B：%d 份 probe --output 都带 schema=%s version=%d"
              % (len(self.runs), self.declared[0], self.declared[1]))

    def test_the_product_and_the_source_declare_the_same_identity(self):
        for label, (_proc, data) in self.runs.items():
            self.assertEqual((data.get("schema"), data.get("version")), self.declared,
                             "physics_probe 的 %s 那一跑产物的身份与源码里的常量不是同一个值"
                             "（两处会漂）：产物 %r vs 源码 %r"
                             % (label, (data.get("schema"), data.get("version")), self.declared))

    def test_an_output_without_the_identity_is_read_as_the_old_format(self):
        _proc, data = self.runs["synthetic"]
        old = {key: value for key, value in data.items() if key not in ("schema", "version")}
        self.assertEqual(probe_identity_missing(old), ["schema", "version"],
                         "with both halves removed the reading still says it has an identity => the old and new readings cannot tell them apart")
        half = dict(old, schema=data["schema"])
        self.assertEqual(probe_identity_missing(half), ["version"],
                         "with only the schema left the reading has to name the missing version")
        print("[T77] 判据 B：缺身份的产物被读成旧格式（点名 %r），只给一半也被点名"
              % (probe_identity_missing(old),))

    def test_dropping_the_identity_is_red_and_names_the_half(self):
        pairs = load_pairs(ROOT, [PROBE_REPORT_FILE])
        self.assertEqual(probe_report_identity_offenders(pairs), [],
                         "the control group (the untouched file) is already red: this criterion has no discriminating power")
        identity_lines = [line for line in lex_lines(pairs[0][1])[0]
                          if "json +=" in line and ("kProbeOutputSchema" in line or
                                                    "kProbeOutputVersion" in line)]
        self.assertEqual(len(identity_lines), 2, "身份两半在源码里不是两行：%r" % identity_lines)
        version_line = [line for line in identity_lines if "kProbeOutputVersion" in line][0]
        half = patch_pairs(pairs, PROBE_REPORT_FILE, version_line, "")
        half_offenders = probe_report_identity_offenders(half)
        self.assertTrue(any("version" in item for item in half_offenders),
                        "只给一半（摘掉 version）却没红：%r" % (half_offenders,))
        both = patch_pairs(pairs, PROBE_REPORT_FILE, "\n".join(identity_lines), "")
        both_offenders = probe_report_identity_offenders(both)
        self.assertTrue(any("schema" in item for item in both_offenders) and
                        any("version" in item for item in both_offenders),
                        "两半都摘掉却没同时点名两个：%r" % (both_offenders,))
        print("[T77] 判据 B 红臂：摘掉 version -> %s" % half_offenders[0])
        print("[T77] 判据 B 红臂：两半都摘 -> %s" % "；".join(both_offenders))

# ------------------------------------------------------------------ 判据 C：第三个世界被点名（physics_selftest）
#
# 不变量：physics_selftest 是**另一个独立世界**（它的配方编译在二进制里：帧率 30、重力 (0,-98,0)、
# 默认 N=2、自己的地面盒与两个单位盒、自己的阻尼配方，不读任何 profile 文件）。这件事必须由它自己说出来，
# 而 --profile 要么**一致**（那时它不改变这一跑的数，给一条点名 WARN、rc=0），要么**点名拒绝**
# （那份 profile 会给出另一个世界，本算子无法履行它）—— 不许"接受并忽略"。
#
# 为什么选"显式化 + 拒绝"而不是"并进同一个驱动器"：spec 的「登记不做」第 8 条记着这个算子的价值恰在
# "另一个独立世界"，只要求它在常量与 profile 不一致时报出来；而"并进去"要把它自己的地面盒/两个单位盒/
# 阻尼配方整套换成 MMDM 世界，改的是它的数、也不再是那个朴素 Bullet 冒烟测试。
SELFTEST_WORLD_MARK = "its own independent world"
SELFTEST_RECIPE_TEXT = ("frame_rate=30", "gravity=(0, -98, 0)", "default N=2")


def selftest_run(*argv):
    """跑一次 physics_selftest（CLI），交回 (proc, stdout+stderr)。"""
    proc = subprocess.run([cli_exe(), "physics_selftest", *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=600, cwd=ROOT)
    return proc, text_of(proc)


def other_world_profile(tag="other-world"):
    """stable 的副本，只改三处**配方常量**（帧率 / 重力 / 默认 N）—— 那就是另一个世界。"""
    os.makedirs(TMP, exist_ok=True)
    with open(os.path.join(ROOT, "profiles", "stable.json"), encoding="utf-8") as handle:
        document = json.load(handle)
    document["frame_rate"] = 60
    document["gravity"] = [0, -50, 0]
    document["substeps"] = {"default": 4, "allowed": [1, 2, 4]}
    path = os.path.join(TMP, tag + ".json")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return path


class TheThirdWorldIsNamedAndRefusesTest(unittest.TestCase):
    """★ 判据 C ★：独立世界被点名；--profile 要么一致（WARN，rc=0），要么点名拒绝（rc≠0）。"""

    def test_the_operator_names_its_own_world(self):
        proc, text = selftest_run()
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn(SELFTEST_WORLD_MARK, text,
                      "physics_selftest 没有点名它是另一个独立世界：读的人只能靠读源码才知道"
                      "他看到的数不是 bake / 物理探针那个世界里的数：\n" + text[:600])
        for token in SELFTEST_RECIPE_TEXT:
            self.assertIn(token, text, "点名里缺了配方常量 %r" % token)
        # 正控：它点名的就是它真的用的那几个数（没给 --profile 时与改动前逐行相同的那几栏）。
        self.assertIn("N=2", text)
        self.assertIn("steps=180", text)
        self.assertNotIn("[WARN]", text, "没给 --profile 时不该有警告（既有判据）：\n" + text[:600])

    def test_a_profile_that_agrees_is_a_named_warning_not_a_refusal(self):
        proc, text = selftest_run("--profile", "stable")
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn("--profile 'stable'", text)
        self.assertIn("NO effect", text)

    def test_a_profile_that_would_change_the_world_is_refused_by_name(self):
        path = other_world_profile()
        proc, text = selftest_run("--profile", path)
        self.assertNotEqual(proc.returncode, 0,
                            "一个会给出另一个世界的 profile 被接受了（rc=0）：这正是「接受并忽略」\n"
                            + text[:800])
        self.assertIn("[FAIL]", text)
        self.assertIn(path, text, "the refusing run did not name which profile it refused")
        for token in ("frame_rate=60", "gravity=(0, -50, 0)", "default N=4"):
            self.assertIn(token, text, "拒绝的理由里没有点名不一致的那一项 %r" % token)
        self.assertNotIn("[OK] bullet 2.76 linked", text,
                         "the refusing run ran the recipe anyway: the refusal has to happen before the world is built")
        print("[T77] 判据 C：另一个世界（帧率/重力/默认 N 都不一致）被点名拒绝（rc=%d）" % proc.returncode)

    def test_an_explicit_n_only_removes_the_n_conflict(self):
        path = other_world_profile()
        proc, text = selftest_run("--profile", path, "--substeps", "4")
        self.assertNotEqual(proc.returncode, 0,
                            "--substeps 抵掉 N 那一项之后，帧率与重力两项仍然必须拒绝：\n" + text[:800])
        self.assertIn("frame_rate=60", text)
        self.assertIn("gravity=(0, -50, 0)", text)
        self.assertNotIn("default N=4", text,
                         "--substeps 给了 N 之后不该再拿 profile 的默认 N 说事（那一项已经被覆写）：\n"
                         + text[:800])

if __name__ == "__main__":
    unittest.main(verbosity=2)
