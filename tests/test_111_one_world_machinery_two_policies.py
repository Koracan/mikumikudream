#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""世界怎么推进是一套公共结构，两条预览平等站在上面（real-time-preview 票 01）。

判什么（每条都有正控，和一条**真的会红**的反证）：

1. **公共结构里没有模式**（文本判据）：src/core/physics_stepper.h 与 src/physics/** 里不出现任何一个
   模式名或模式值。反证：把一个模式名注入那份文本 => 红，并点名文件、行与那个词。
2. **三条重建判定各一条判据**：帧号倒回 / 世界输入水印换了 / 同一帧重跑。三条都从物理层搬到了导出
   预览那条策略（src/session/timeline_world.cpp 的 ExportWorldPolicy），搬完之后一条都不许弱。每条都有：
   * 正控（一次真跑的读数：world_rebuild_reason / rewinds / 帧摘要 / 骨矩阵 sha256）；
   * 反证（$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT 点名那一条 => 同一条读数必须变，红里点名判什么）。
3. **"在同一帧上续走"那一条口**：continue_substeps 在世界已经在的那一帧上再走 k 个子步，**不重置**。
   反证：$MMDM_PHYSICS_CONTINUE_RESETS=1 把这一口退化成"重置 + 重放" => 红。
4. **形状那一半**：三条判定的源码文本里必须看得见世界输入水印与严格的时间回溯比较
   （把"改回只看帧号"写回去 => 红）。

读数全部从**一次真跑**里取：timeline_dump 的 JSON、脚本入口写下来的骨矩阵、physics_probe 的 --output。
不读内部类、不判私有顺序。

前置：真资产 miku.pmx + lamb-long.vmd（缺 => 红，不是 skip —— 这一族判的是产品，不是工具链）。
"""
# WINDOW-MODULE: 本模块起窗口进程（timeline_dump 与 python 两个入口都起 mmdm_gui.exe），所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。冷启的数是真的数出来的
#   （数在 subprocess.Popen 那条缝上），不是按耗时估的；逐字一样的命令行共享一次启动。
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from ground_truth import require_lamb, require_miku  # noqa: E402
import hashing  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t111-one-world-machinery")
CLI = os.path.join(ROOT, "build", "mmdm.exe")

#: 导出预览那条策略的源码：三条重建判定只住在这里。
POLICY_SOURCE = "src/session/timeline_world.cpp"

#: 模式的名字与取值（两个入口名字 + 世界起点的两个取值 + 那个枚举的名字）。判据只认这些**英文**名字：
#: 注释里的中文说法由评审管，判据不判措辞。
MODE_TOKENS = ("kPreviewExport", "kPreviewRealTime", "WorldStartPoint", "WorldStart",
               "start-frame", "current-state", "real-time", "preview", "export")

WEAKEN_ENV = "MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT"
WEAKEN_VALUES = ("frame-rewound", "world-inputs-changed", "same-frame-rerun")

#: 注入世界输入的那条缝（判据的开关，不是产品行为）。
INJECT_ENV = "MMDM_TIMELINE_INJECT_WORLD_INPUT"
INJECT_FRAME_ENV = "MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME"

#: 续走那一口的反证开关。
CONTINUE_RESET_ENV = "MMDM_PHYSICS_CONTINUE_RESETS"

#: 注入是判据的自变量：运行必须从"没有注入"出发，否则读到的读数不是产品自己的。
INJECT_ENV_ALL = ("MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
                  "MMDM_TIMELINE_WRITE_EDIT", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
                  WEAKEN_ENV, INJECT_ENV, INJECT_FRAME_ENV, CONTINUE_RESET_ENV)

BACKWARDS_FROM = 40
BACKWARDS_TO = 3
INJECT_AT_FRAME = 8
SEAM_FRAMES = "0-20"
EDIT_FRAME = 20


def gui_env(**extra):
    """窗口进程的环境：Qt 的 bin 进 PATH、离屏平台、注入全部摘干净。"""
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in INJECT_ENV_ALL:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    return env


def run_gui(*argv, **kwargs):
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui got surplus keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace",
                          env=gui_env(**extra), cwd=ROOT)


def run_cli(*argv, **kwargs):
    """起一次命令行那个程序（mmdm.exe 不链 Qt，所以它一次窗口冷启都不占）：时间轴那条读数走这一条缝。

    环境与窗口那一条缝同形（注入全部摘干净、由调用方点名的那几项再放回去）—— 换的只是启动器。
    """
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("%s is missing; build it: mise run build" % CLI)
    return subprocess.run([CLI, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace",
                          env=gui_env(**extra), cwd=ROOT)


def os_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def timeline_dump(name, *argv, **kwargs):
    """一次 timeline_dump：那一跑自己的 JSON 报告就是这里的唯一读数来源。"""
    path = os_path(name + ".json")
    rm(path)
    full = ["timeline_dump", "--output", path, "--model", require_miku(), "--motion", require_lamb()]
    full.extend(argv)
    proc = run_cli(*full, env=kwargs.pop("env", None))
    if kwargs:
        raise TypeError("timeline_dump got surplus keyword arguments: %r" % (kwargs,))
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def digests(data):
    return [request["frames"]["digest"] for request in data["requests"]]


def reasons(data):
    return [request["world_rebuild_reason"] for request in data["requests"]]


def evaluations_delta(data):
    """最后一条请求**自己**做了几次求值（两条累计读数相减）。"""
    return data["requests"][-1]["evaluations"] - data["requests"][0]["evaluations"]


def source_pairs(rels):
    """把仓库里的源码读成 (相对路径, 文本) 一对一对（判据只读，不改工作树）。"""
    pairs = []
    for rel in rels:
        path = os.path.join(ROOT, rel.replace("/", os.sep))
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace", newline="") as handle:
            pairs.append((rel, handle.read()))
    return pairs


def carries_the_operator_surface(text):
    """这一份源码是不是**交出算子声明**的那一面（算子的工厂与这一模块的清单）。

    它不进公共结构那片扫面：一条算子的声明当然会说"这一跑是哪个模式的一跑"（模式是那条算子的事实），
    而这里判的是**两条预览共用的那套结构**不许认得模式。分开的判据是内容而不是文件名 —— 交出一个
    make_*_operator（或者它就是这一模块的算子清单）的文件属于算子面，其余属于世界机械。
    """
    return ("Operator make_" in text) or ("std::vector<Operator> physics_operators()" in text)


def machinery_pairs():
    """公共结构的源码：src/physics 下那些**不交出算子声明**的 .h/.cpp + 接口那一个文件。

    漏一个就是漏一片，所以这里只按"它是不是算子面"这一条事实排除，不按文件名点将；那一边的
    正控是 tests/test_141 的 TheCommonStructureNamesNoMode：它点名三份文件必须在扫面上，于是
    "排除"吞不掉机械那一半。
    """
    base = os.path.join(ROOT, "src", "physics")
    rels = []
    for name in sorted(os.listdir(base)):
        if not name.endswith((".h", ".cpp")):
            continue
        path = os.path.join(base, name)
        with open(path, encoding="utf-8", errors="replace", newline="") as handle:
            if carries_the_operator_surface(handle.read()):
                continue
        rels.append("src/physics/" + name)
    rels.append("src/core/physics_stepper.h")
    return source_pairs(rels)


def patch_pairs(pairs, victim, anchor, replacement):
    """把 anchor 换成 replacement（只换一次），其余原样 —— 反证就在真实文件的文本上做。"""
    out = []
    for rel, text in pairs:
        if rel != victim:
            out.append((rel, text))
            continue
        if anchor not in text:
            raise AssertionError("the counter-evidence anchor is not in %s (the criterion has come adrift "
                                 "from the code): %r" % (victim, anchor))
        out.append((rel, text.replace(anchor, replacement, 1)))
    return out


def code_lines(text):
    """去掉 // 注释之后的那些行（判"文本里有没有某个词"时不判注释：注释的措辞由评审管）。"""
    out = []
    for line in text.split("\n"):
        cut = line.find("//")
        if cut >= 0:
            line = line[:cut]
        out.append(line)
    return out


def token_offenders(pairs, tokens):
    found = []
    for rel, text in pairs:
        for index, token, excerpt in offenders_of(code_lines(text), tokens):
            found.append("%s:%d names the mode word %r (%s)" % (rel, index, token, excerpt))
    return found


def offenders_of(lines, tokens):
    found = []
    for index, line in enumerate(lines, start=1):
        for token in tokens:
            if token in line:
                found.append((index, token, line.strip()[:120]))
    return found


# ------------------------------------------------------------------ 判据 1：公共结构里没有模式

# ------------------------------------------------------------------ 判据 2-1：帧号倒回

class TheFrameRewoundJudgmentTest(unittest.TestCase):
    """判据 ：往回擦（世界从起始帧那条路）必须重建世界。

    正控读四个互相独立的见证：重建理由那一格、回溯计数、这一趟做了几次求值（从起始帧连续跑）、以及
    "同一个帧号的字节与直接擦到它逐位相同"（回溯重建的全部意义）。
    反证把这一条判定关掉：同一个 Run 上理由变成 none、计数归零、帧字节与直接擦到它的那一份**不同**
    （世界带着上一段的历史走了）—— 三条里任意一条都够红。
    """

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.data = timeline_dump("rewind-export", "--preview", "export",
                                          "--scrub", "%d,%d" % (BACKWARDS_FROM, BACKWARDS_TO))
        assert cls.proc.returncode == 0 and cls.data is not None, text_of(cls.proc)
        cls.direct_proc, cls.direct = timeline_dump("rewind-direct", "--preview", "export",
                                                    "--scrub", str(BACKWARDS_TO))
        assert cls.direct_proc.returncode == 0 and cls.direct is not None, text_of(cls.direct_proc)
        cls.rt_proc, cls.rt = timeline_dump("rewind-realtime", "--preview", "real-time",
                                           "--scrub", "%d,%d" % (BACKWARDS_FROM, BACKWARDS_TO))
        assert cls.rt_proc.returncode == 0 and cls.rt is not None, text_of(cls.rt_proc)
        cls.weak_proc, cls.weak = timeline_dump("rewind-weakened", "--preview", "export",
                                                "--scrub", "%d,%d" % (BACKWARDS_FROM, BACKWARDS_TO),
                                                env={WEAKEN_ENV: "frame-rewound"})
        assert cls.weak_proc.returncode == 0 and cls.weak is not None, text_of(cls.weak_proc)
        print("[T111] frame-rewound: export %s | real-time %s"
              % (reasons(cls.data), reasons(cls.rt)))
        print("[T111] frame-rewound: export rewinds=%d evaluations_delta=%d digest=%s | weakened %s"
              % (cls.data["rewinds"], evaluations_delta(cls.data),
                 digests(cls.data)[-1][:16], reasons(cls.weak)))

    def test_a_backwards_scrub_rebuilds_the_world_from_the_start_frame(self):
        last = self.data["requests"][-1]
        self.assertEqual(last["world_rebuild_reason"], "frame-rewound", last)
        self.assertGreaterEqual(self.data["rewinds"], 1, self.data.get("log"))
        self.assertTrue(last["rewound"], "the request does not report the rebuild: %r" % last)
        self.assertEqual(evaluations_delta(self.data), BACKWARDS_TO + 1,
                         "the export path did not re-run continuously from the start frame to the target "
                         "(it evaluated %d frames)" % evaluations_delta(self.data))
        self.assertEqual(last["world_frame_before"], BACKWARDS_FROM, last)
        self.assertEqual(last["world_frame_after"], BACKWARDS_TO, last)

    def test_the_rebuilt_frame_is_the_same_frame_as_a_direct_scrub(self):
        self.assertEqual(digests(self.data)[-1], digests(self.direct)[-1],
                         "after the rebuild the same frame number gave other bytes: the rewind did not "
                         "reproduce a first pass")

    def test_the_realtime_path_does_not_rebuild_when_the_scrub_goes_backwards(self):
        """对照臂：世界的起点是当前状态时，往回擦**不是**回溯（这一条判据不能把那条路判红）。"""
        self.assertEqual(self.rt["world_start"], "current-state", self.rt["world_start"])
        self.assertEqual(reasons(self.rt), ["none"] * len(self.rt["requests"]), reasons(self.rt))
        self.assertEqual(self.rt["rewinds"], 0, self.rt.get("log"))
        self.assertEqual(evaluations_delta(self.rt), 1,
                         "a backwards scrub on the real-time path evaluated more than the target frame")
        self.assertNotEqual(digests(self.rt)[-1], digests(self.data)[-1],
                            "the real-time path reproduced the export path bytes: the world did not keep going")

    def test_weakening_this_one_judgment_is_red_and_names_what_it_judged(self):
        """反证：只把"帧号倒回"这一条判定关掉，上面每一条读数都必须变。"""
        self.assertEqual(reasons(self.weak), ["none"] * len(self.weak["requests"]), reasons(self.weak))
        self.assertEqual(self.weak["rewinds"], 0,
                         "weakening the frame-rewound judgment still rebuilt the world: %r"
                         % self.weak.get("log"))
        self.assertEqual(evaluations_delta(self.weak), BACKWARDS_TO + 1,
                         "the weakened run did not evaluate the same number of frames, so the comparison "
                         "is not about the judgment any more: %d" % evaluations_delta(self.weak))
        self.assertNotEqual(digests(self.weak)[-1], digests(self.direct)[-1],
                            "weakening the frame-rewound judgment still reproduced the direct scrub: the "
                            "world was rebuilt after all, so the criterion cannot see the weakening")


# ------------------------------------------------------------------ 判据 2-2：世界输入水印换了

class TheWorldInputsChangedJudgmentTest(unittest.TestCase):
    """判据 ：同一帧号换一处世界输入必须重建世界（漏掉它，世界会带着上一份输入的动量继续跑）。

    生产路径上换一处世界输入 = 换一次会话，所以这条判定**不可达** —— 判据的自变量由一条注入缝给
    （$MMDM_TIMELINE_INJECT_WORLD_INPUT），而判定仍然是策略自己做的：策略看到的水印变了，才请求重建。
    三条见证：理由那一格、注入之前的帧与不给缝的对照臂逐位相同、注入之后的帧与对照臂不同。
    反证只把这一条判定关掉：注入之后的帧与对照臂**逐位相同**（输入换了而世界没换）=> 红。
    """

    @classmethod
    def setUpClass(cls):
        inject = {INJECT_ENV: "gravity", INJECT_FRAME_ENV: str(INJECT_AT_FRAME)}
        cls.control_proc, cls.control = timeline_dump("input-control", "--play", SEAM_FRAMES)
        assert cls.control_proc.returncode == 0 and cls.control is not None, text_of(cls.control_proc)
        cls.proc, cls.data = timeline_dump("input-injected", "--play", SEAM_FRAMES, env=inject)
        assert cls.proc.returncode == 0 and cls.data is not None, text_of(cls.proc)
        cls.none_proc, cls.none = timeline_dump("input-injected-none", "--play", SEAM_FRAMES,
                                               env={INJECT_ENV: "none",
                                                    INJECT_FRAME_ENV: str(INJECT_AT_FRAME)})
        assert cls.none_proc.returncode == 0 and cls.none is not None, text_of(cls.none_proc)
        cls.weak_proc, cls.weak = timeline_dump("input-weakened", "--play", SEAM_FRAMES,
                                                env=dict(inject, **{WEAKEN_ENV: "world-inputs-changed"}))
        assert cls.weak_proc.returncode == 0 and cls.weak is not None, text_of(cls.weak_proc)
        print("[T111] world-inputs-changed: at frame %d control=%s injected=%s weakened=%s; frames from it on"
              " that differ from the control: %s"
              % (INJECT_AT_FRAME, reasons(cls.control)[INJECT_AT_FRAME],
                 reasons(cls.data)[INJECT_AT_FRAME], reasons(cls.weak)[INJECT_AT_FRAME],
                 [i for i in range(INJECT_AT_FRAME, len(digests(cls.data)))
                  if digests(cls.data)[i] != digests(cls.control)[i]]))

    def test_a_changed_world_input_rebuilds_the_world_while_the_frame_number_stands_still(self):
        self.assertEqual(reasons(self.data)[INJECT_AT_FRAME], "world-inputs-changed", reasons(self.data))
        self.assertEqual(reasons(self.data)[:INJECT_AT_FRAME], ["none"] * INJECT_AT_FRAME,
                         "the world was rebuilt before the injected frame: %r" % reasons(self.data))
        self.assertGreaterEqual(self.data["rewinds"], 1, self.data.get("log"))

    def test_the_injection_takes_effect_from_the_frame_it_names(self):
        before = digests(self.data)[:INJECT_AT_FRAME]
        self.assertEqual(before, digests(self.control)[:INJECT_AT_FRAME],
                         "the frames BEFORE the injected frame already differ: the injection is not the only "
                         "thing that moved")
        changed = [index for index in range(INJECT_AT_FRAME, len(digests(self.data)))
                   if digests(self.data)[index] != digests(self.control)[index]]
        self.assertNotEqual(changed, [],
                            "every frame after the changed input is still the same as the control arm: the "
                            "world was not rebuilt under the new input")

    def test_the_injection_with_a_none_mode_moves_nothing(self):
        """注入缝的正控：mode=none 那一跑与不给缝的对照臂逐位相同（缝自己不许动世界）。"""
        self.assertEqual(digests(self.none), digests(self.control),
                         "the mode=none injection moved the world")
        self.assertEqual(reasons(self.none), ["none"] * len(self.none["requests"]), reasons(self.none))
        self.assertEqual(self.none["rewinds"], 0, self.none.get("log"))

    def test_weakening_this_one_judgment_is_red_and_names_what_it_judged(self):
        """反证：只把"世界输入换了"这一条判定关掉 => 输入换了而世界没换。"""
        self.assertEqual(reasons(self.weak)[INJECT_AT_FRAME], "none",
                         "weakening the world-input judgment still rebuilt the world: %r" % reasons(self.weak))
        self.assertEqual(digests(self.weak), digests(self.control),
                         "weakening the world-input judgment changed the bytes: the world was rebuilt after "
                         "all, so the criterion cannot see the weakening")

# ------------------------------------------------------------------ 判据 2-3：同一帧重跑

EDIT_SCRIPT = "\n".join([
    "import os",
    "import mmdm",
    "",
    "def session_call(name, **params):",
    "    return mmdm.invoke_operator(name, **params)['data']",
    "",
    "out = os.environ['T111_DIR']",
    "tag = os.environ['T111_TAG']",
    "frame = FRAME_VALUE",
    "session_call('select_bone', index=0)",
    "session_call('set_frame', frame=frame)",
    "session_call('dump_bones', output=os.path.join(out, tag + '-before.jsonl'))",
    "session_call('edit_pose', component='py', value=1.0)",
    "session_call('dump_bones', output=os.path.join(out, tag + '-after.jsonl'))",
    "print('[t111] ' + tag)",
]).replace("FRAME_VALUE", str(EDIT_FRAME))


def sha256_file(path):
    #   盘上那些字节的 sha256（唯一一份实现在 tools/hashing.py；只算字节，不做行尾归一化）。
    return hashing.sha256_file(path)


def edit_arm(name, *, preview, start=None, env=None):
    """script entry arm: stand on frame N, read one bone dump, change one component, read it again.

    The readings are those two files (this session evaluator per-bone world matrices right now) --
    what one real run wrote down.
    """
    script = os_path("edit-script.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(EDIT_SCRIPT)
    argv = ["python", "--script", script, "--model", require_miku(), "--motion", require_lamb(),
            "--preview", preview]
    if start is not None:
        argv += ["--start", str(start)]
    run_env = {"T111_DIR": TMP, "T111_TAG": name}
    run_env.update(env or {})
    proc = run_gui(*argv, env=run_env)
    before = os_path(name + "-before.jsonl")
    after = os_path(name + "-after.jsonl")
    return {"proc": proc, "before": before, "after": after,
            "before_sha256": sha256_file(before) if os.path.isfile(before) else "",
            "after_sha256": sha256_file(after) if os.path.isfile(after) else ""}


class TheSameFrameRerunJudgmentTest(unittest.TestCase):
    """Criterion: the same frame number asked again, and the world already stepped it, must be rebuilt.

    Shape: four arms of the same string of session actions, one word apart (--preview / --start).
    After the edit the world stands on the frame it is on, and re-reading that frame is the same frame
    number asked again:
      * export (start 0): the edit invalidates the world, so it replays continuously from the start frame;
      * real-time (start 0): the world stays, and the same-frame-rerun judgment re-seeds it ON THAT FRAME;
      * real-time (start = that frame): a world seeded on that frame to begin with, so it is the byte-for-byte
        twin of the real-time arm after the edit.
    The twin is a **real-time** arm, not an export one: the real-time copy carries no seed transient while the
    export copy runs the profile's pre-roll from the start frame (spec section 2), so the two previews are two
    worlds from the first frame -- an export arm seeded on that frame would differ for a reason that has nothing
    to do with this judgment. The counter-proof weakens only that one judgment: the real-time arm no longer
    re-seeds, so its bytes differ from the twin -- red.
    """

    @classmethod
    def setUpClass(cls):
        cls.rt = edit_arm("edit-rt", preview="real-time")
        cls.ex = edit_arm("edit-ex", preview="export")
        cls.here = edit_arm("edit-here", preview="real-time", start=EDIT_FRAME)
        cls.weakened = edit_arm("edit-rt-weakened", preview="real-time",
                                env={WEAKEN_ENV: "same-frame-rerun"})
        for arm in (cls.rt, cls.ex, cls.here, cls.weakened):
            assert arm["proc"].returncode == 0, text_of(arm["proc"])
        print("[T111] same-frame-rerun: rt %s | export %s | real-time seeded at that frame %s | weakened %s"
              % (cls.rt["after_sha256"][:16], cls.ex["after_sha256"][:16],
                 cls.here["after_sha256"][:16], cls.weakened["after_sha256"][:16]))

    def test_the_edit_is_visible_on_every_arm(self):
        for name, arm in (("real-time", self.rt), ("export", self.ex), ("start-at-frame", self.here)):
            with self.subTest(arm=name):
                self.assertTrue(arm["before_sha256"], "the bone exit wrote nothing")
                self.assertNotEqual(arm["after_sha256"], arm["before_sha256"],
                                    "%s: the frame still holds the bytes from before the edit" % name)

    def test_the_two_previews_are_two_worlds_from_the_first_frame(self):
        #   实时那份没有播种暂态，导出那份跑完 profile 的预滚 ⇒ 两条路从第一帧起就是两份世界（规格 §二）。
        #   这条读数也是下面那条判据为什么拿**实时**那一臂当孪生、而不拿导出那一臂当孪生的原因。
        self.assertNotEqual(self.rt["before_sha256"], self.ex["before_sha256"],
                            "the real-time copy and the export copy came out the same before the edit: one of "
                            "the two is not doing what it says (the real-time world carries no seed transient)")

    def test_the_twin_arm_is_not_trivially_the_same_world(self):
        #   控制组：改之前，"从起始帧跑过来"那一份与"站在那一帧起跑"那一份**不是**同一批字节 ——
        #   否则改之后那句"等于站在那一帧起跑的那一份"是在空转。
        self.assertNotEqual(self.rt["before_sha256"], self.here["before_sha256"],
                            "the replayed world and the world seeded on that frame are the same before the "
                            "edit, so the equality after it would not mean anything")

    def test_the_realtime_world_is_reseeded_on_the_frame_it_stands_on(self):
        self.assertEqual(self.rt["after_sha256"], self.here["after_sha256"],
                         "after the edit the real-time world is neither the export replay nor the world of a "
                         "session that starts at the frame it stands on: the same-frame-rerun judgment did "
                         "not re-seed the world on that frame")
        self.assertNotEqual(self.rt["after_sha256"], self.ex["after_sha256"],
                            "the real-time path produced the export path bytes after the edit")

    def test_weakening_this_one_judgment_is_red_and_names_what_it_judged(self):
        self.assertNotEqual(self.weakened["after_sha256"], self.here["after_sha256"],
                            "weakening the same-frame-rerun judgment still re-seeded the world on that "
                            "frame: the criterion cannot see the weakening")
        self.assertEqual(self.weakened["before_sha256"], self.rt["before_sha256"],
                         "the weakened arm is not the same session as the control arm before the edit")


if __name__ == "__main__":
    unittest.main(verbosity=2)


# ------------------------------------------------------------------ 判据 3：在同一帧上续走

CLI_EXE = os.path.join(ROOT, "build", "mmdm.exe")
CONTINUE_K = 3
CONTINUE_FRAMES = 5
CONTINUE_SUBSTEPS = 2


def continue_probe(env=None):
    """跑一次 physics_probe（合成场景 chain-clean）：可见帧跑完之后在同一帧上再走 k 个子步。"""
    out = os_path("continue.json")
    rm(out)
    argv = [CLI_EXE, "physics_probe", "--synthetic", "chain-clean",
            "--frames", str(CONTINUE_FRAMES), "--substeps", str(CONTINUE_SUBSTEPS),
            "--continue_substeps", str(CONTINUE_K), "--output", out]
    run_env = gui_env(**(env or {}))
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=run_env)
    data = None
    if os.path.isfile(out):
        with open(out, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


# ------------------------------------------------------------------ 判据 4：形状那一半

POLICY_BODY_START = "WorldRebuildReason ExportWorldPolicy::rebuild_reason(const PhysicsStepper &stepper, FrameIndex target,"
POLICY_BODY_END = "WorldRebuildReason ExportWorldPolicy::apply(PhysicsStepper &stepper, Scene &scene, FrameIndex target,"
FRAME_ONLY_ANCHOR = "target < readings.world_frame"
DIGEST_ANCHOR = "readings.built_inputs_digest"


def policy_body(pairs):
    text = dict(pairs)[POLICY_SOURCE]
    start = text.find(POLICY_BODY_START)
    end = text.find(POLICY_BODY_END)
    if start < 0 or end <= start:
        raise AssertionError("cannot find the export policy passage in %s (the criterion has come adrift from "
                             "the code)" % POLICY_SOURCE)
    return text[start:end]


def policy_offenders(pairs):
    """三条判定都必须写在策略的源码里：世界输入水印、严格的时间回溯、以及"同一帧 + 已经走过"。"""
    body = policy_body(pairs)
    problems = []
    if DIGEST_ANCHOR not in body:
        problems.append("%s: the export policy does not read the world-input watermark (%r): the rebuild "
                        "rule went back to the frame number only" % (POLICY_SOURCE, DIGEST_ANCHOR))
    if FRAME_ONLY_ANCHOR not in body:
        problems.append("%s: the export policy has no strict backwards comparison (%r)"
                        % (POLICY_SOURCE, FRAME_ONLY_ANCHOR))
    if "steps != readings.steps_at_frame_begin" not in body:
        problems.append("%s: the export policy no longer sees that the world already stepped this frame"
                        % POLICY_SOURCE)
    return problems
