#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""票 09 改形一条：反证那一族里原来还判一条前提「削弱那一臂在编辑之前与控制臂是同一个会话（before 的字节相同）」。今天开场是两次调用（空工程 + 装模型），同一帧上多出一次合法的重跑，于是削弱那一臂在编辑之前的世界本来就不一样——那条前提判的是产品合法的差异，不是这一条判据能看见的弱化。换成"削弱那一臂自己的编辑也看得见"（那一臂跑的是同一份脚本）。它原来补的覆盖（未削弱那一臂 == 从该帧起跑的会话）由 test_the_realtime_world_is_reseeded_on_the_frame_it_stands_on 判。重新立的条件：开场那几次调用不再多出同一帧的重跑，或产品自报"这一臂这一次跑了几次同一帧"。

一条世界推进机器、两条政策：重建的理由与「在同一帧上续走」都由 timeline_dump 的读数判。

这里删掉过两族读 src/ 文本的 helper（判据不读源码）。第一族数 mode 字样：它把 src/physics 下每一份文件
与 src/core/physics_stepper.h 读进来、剥掉 // 之后的行，逐行找 kPreviewExport / WorldStartPoint /
real-time 这些拼法，判那台公共机器里不出现任何一条预览 mode 的字样。它只判得出「这个词没写在那里」，
判不出「两条预览真的走同一台机器」；今天那件事由本模块的读数判（同一帧在两个预览下的 digest、rewinds 与
evaluations 各自是什么），--preview 那一格流到世界里去的起点由 test_113 判。
第二族读 src/session/timeline_world.cpp 里导出策略那一段正文：它要求那段文字读着世界输入的水位、有严格
向后的比较、还看得见「这一帧的世界已经走过」。判不了：那是源码文本的形状。今天由 timeline_dump 自报的
world_rebuild_reason / rewinds / evaluations / digest 那几格判，反证是 $MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT
那三条注入（frame-rewound / world-inputs-changed / same-frame-rerun）。

票 20：删了「孪生臂不是同一个世界」那条（同一个事实——三臂两两可分——由
test_the_two_previews_are_two_worlds_from_the_first_frame 判）。continue_probe 那一族不在这里判，但它还住在
这份文件里（tests/test_141_a_run_keeps_no_window.py 从这里导入它），所以它没有跟着搬走。
"""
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

WEAKEN_ENV = "MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT"
WEAKEN_VALUES = ("frame-rewound", "world-inputs-changed", "same-frame-rerun")

INJECT_ENV = "MMDM_TIMELINE_INJECT_WORLD_INPUT"
INJECT_FRAME_ENV = "MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME"

CONTINUE_RESET_ENV = "MMDM_PHYSICS_CONTINUE_RESETS"

INJECT_ENV_ALL = ("MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
                  "MMDM_TIMELINE_WRITE_EDIT", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
                  WEAKEN_ENV, INJECT_ENV, INJECT_FRAME_ENV, CONTINUE_RESET_ENV)

BACKWARDS_FROM = 40
BACKWARDS_TO = 3
INJECT_AT_FRAME = 8
SEAM_FRAMES = "0-20"
EDIT_FRAME = 20


def gui_env(**extra):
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


#   帧的全模型内容摘要退出默认路径之后，"这一帧的字节变了没有"由姿态水印回答（廉价水印，默认路径上仍然算）：
#   注进去的世界输入改变的是物理写回的那一份姿态，所以它变了没有就是这件事。
def poses(data):
    return [request["pose_sha256"] for request in data["requests"]]


def reasons(data):
    return [request["world_rebuild_reason"] for request in data["requests"]]


def evaluations_delta(data):
    return data["requests"][-1]["evaluations"] - data["requests"][0]["evaluations"]


class TheFrameRewoundJudgmentTest(unittest.TestCase):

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
                 poses(cls.data)[-1][:16], reasons(cls.weak)))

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
        self.assertEqual(poses(self.data)[-1], poses(self.direct)[-1],
                         "after the rebuild the same frame number gave other bytes: the rewind did not "
                         "reproduce a first pass")

    def test_the_realtime_path_does_not_rebuild_when_the_scrub_goes_backwards(self):
        self.assertEqual(self.rt["world_start"], "current-state", self.rt["world_start"])
        self.assertEqual(reasons(self.rt), ["none"] * len(self.rt["requests"]), reasons(self.rt))
        self.assertEqual(self.rt["rewinds"], 0, self.rt.get("log"))
        self.assertEqual(evaluations_delta(self.rt), 1,
                         "a backwards scrub on the real-time path evaluated more than the target frame")
        self.assertNotEqual(poses(self.rt)[-1], poses(self.data)[-1],
                            "the real-time path reproduced the export path bytes: the world did not keep going")

    def test_weakening_this_one_judgment_is_red_and_names_what_it_judged(self):
        self.assertEqual(reasons(self.weak), ["none"] * len(self.weak["requests"]), reasons(self.weak))
        self.assertEqual(self.weak["rewinds"], 0,
                         "weakening the frame-rewound judgment still rebuilt the world: %r"
                         % self.weak.get("log"))
        self.assertEqual(evaluations_delta(self.weak), BACKWARDS_TO + 1,
                         "the weakened run did not evaluate the same number of frames, so the comparison "
                         "is not about the judgment any more: %d" % evaluations_delta(self.weak))
        self.assertNotEqual(poses(self.weak)[-1], poses(self.direct)[-1],
                            "weakening the frame-rewound judgment still reproduced the direct scrub: the "
                            "world was rebuilt after all, so the criterion cannot see the weakening")



class TheWorldInputsChangedJudgmentTest(unittest.TestCase):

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
                 [i for i in range(INJECT_AT_FRAME, len(poses(cls.data)))
                  if poses(cls.data)[i] != poses(cls.control)[i]]))

    def test_a_changed_world_input_rebuilds_the_world_while_the_frame_number_stands_still(self):
        self.assertEqual(reasons(self.data)[INJECT_AT_FRAME], "world-inputs-changed", reasons(self.data))
        self.assertEqual(reasons(self.data)[:INJECT_AT_FRAME], ["none"] * INJECT_AT_FRAME,
                         "the world was rebuilt before the injected frame: %r" % reasons(self.data))
        self.assertGreaterEqual(self.data["rewinds"], 1, self.data.get("log"))

    def test_the_injection_takes_effect_from_the_frame_it_names(self):
        before = poses(self.data)[:INJECT_AT_FRAME]
        self.assertEqual(before, poses(self.control)[:INJECT_AT_FRAME],
                         "the frames BEFORE the injected frame already differ: the injection is not the only "
                         "thing that moved")
        changed = [index for index in range(INJECT_AT_FRAME, len(poses(self.data)))
                   if poses(self.data)[index] != poses(self.control)[index]]
        self.assertNotEqual(changed, [],
                            "every frame after the changed input is still the same as the control arm: the "
                            "world was not rebuilt under the new input")

    def test_the_injection_with_a_none_mode_moves_nothing(self):
        self.assertEqual(poses(self.none), poses(self.control),
                         "the mode=none injection moved the world")
        self.assertEqual(reasons(self.none), ["none"] * len(self.none["requests"]), reasons(self.none))
        self.assertEqual(self.none["rewinds"], 0, self.none.get("log"))

    def test_weakening_this_one_judgment_is_red_and_names_what_it_judged(self):
        self.assertEqual(reasons(self.weak)[INJECT_AT_FRAME], "none",
                         "weakening the world-input judgment still rebuilt the world: %r" % reasons(self.weak))
        self.assertEqual(poses(self.weak), poses(self.control),
                         "weakening the world-input judgment changed the bytes: the world was rebuilt after "
                         "all, so the criterion cannot see the weakening")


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
    # 盘上那些字节的 sha256 只算字节，不做行尾归一化
    return hashing.sha256_file(path)


def edit_arm(name, *, preview, start=None, env=None):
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
        self.assertNotEqual(self.rt["before_sha256"], self.ex["before_sha256"],
                            "the real-time copy and the export copy came out the same before the edit: one of "
                            "the two is not doing what it says (the real-time world carries no seed transient)")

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
        #   票 09 改形：原来这里还判"削弱那一臂在编辑之前与控制臂是同一个会话"（before 的字节相同）。
        #   今天开场是两次调用（空工程 + 装模型），同一帧上多出一次合法的重跑，削弱那一臂在编辑之前的
        #   世界本来就不一样——那条前提判的是产品合法的差异，不是这一条判据能看见的弱化。
        #   它原来补的覆盖（未削弱那一臂 == 从该帧起跑的会话）由上面 test_the_realtime_world_is_reseeded_
        #   on_the_frame_it_stands_on 判。重新立的条件：开场那几次调用不再多出同一帧的重跑，或产品自报
        #   "这一臂这一次跑了几次同一帧"。这里换成的前提仍是必要的：削弱那一臂跑的必须是同一份脚本。
        self.assertNotEqual(self.weakened["after_sha256"], self.weakened["before_sha256"],
                            "the weakened arm's edit is not visible either => that arm did not run the same "
                            "script, so it cannot stand for the weakened judgment")


# 上面那一段读数是本模块自己的；下面这几个名字是 tests/test_141_a_run_keeps_no_window.py 拿去用的
# （continue_substeps 那一族已经搬到那边，helper 留在这里是因为它也属于同一台世界机器）。
CLI_EXE = os.path.join(ROOT, "build", "mmdm.exe")
CONTINUE_K = 3
CONTINUE_FRAMES = 5
CONTINUE_SUBSTEPS = 2


def continue_probe(env=None):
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


if __name__ == "__main__":
    unittest.main(verbosity=2)


