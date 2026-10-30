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
那三条注入（no-snapshot / world-inputs-changed / same-frame-rerun）。

票 09：往回溯不再丢世界，所以那条"frame-rewound"的理由换成 no-snapshot（够不着快照时才重建），本模块那一段从
判"后退重建"换成判"后退恢复快照并只重放尾段"，同时用 --world-snapshots=off 那一臂把旧行为原样放回来作对照。
no-snapshot 那条注入的反证落在 test_292（它要在足够深的回退上才看得见）。

票 20：删了「孪生臂不是同一个世界」那条（同一个事实——三臂两两可分——由
test_the_two_previews_are_two_worlds_from_the_first_frame 判）。continue_probe 那一族不在这里判，但它还住在
这份文件里（tests/test_141_a_run_keeps_no_window.py 从这里导入它），所以它没有跟着搬走。

票 21：同帧重跑那条判断只属于导出预览，于是 TheSameFrameRerunJudgmentTest 的两条改形/删掉——原来判
"实时预览在同帧编辑之后按该帧重新播种"（等号）改成判它的反面（不等号，字节那一半），而那条削弱臂
（$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT=same-frame-rerun）在实时预览上已经没有东西可拿，反证搬到
test_352（产品级注入 $MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE=1）。理由写在那两处的注释里。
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
#   后退只有两条路，两条都点名：留在快照上（none）与重建（no-snapshot / snapshot-mismatch）。
TWO_PATHS = ("none", "no-snapshot", "snapshot-mismatch")
WEAKEN_VALUES = ("no-snapshot", "world-inputs-changed", "same-frame-rerun")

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


class TheSnapshotRewindTest(unittest.TestCase):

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
        cls.off_proc, cls.off = timeline_dump("rewind-snapshots-off", "--preview", "export",
                                              "--world-snapshots=off",
                                              "--scrub", "%d,%d" % (BACKWARDS_FROM, BACKWARDS_TO))
        assert cls.off_proc.returncode == 0 and cls.off is not None, text_of(cls.off_proc)
        print("[T111] snapshot rewind: export %s | real-time %s"
              % (reasons(cls.data), reasons(cls.rt)))
        print("[T111] snapshot rewind: export rewinds=%d evaluations_delta=%d restored=%s replayed=%d digest=%s"
              " | snapshots off %s"
              % (cls.data["rewinds"], evaluations_delta(cls.data),
                 [r["world_restored_frame"] for r in cls.data["requests"]],
                 cls.data["world_replayed_frames"], poses(cls.data)[-1][:16], reasons(cls.off)))

    #   票 09 改形：这一段原来判"往回溯那一次世界被丢掉、从起始帧重来"（frame-rewound 那个理由 + rewinds>=1 +
    #   evaluations 回到 0..target）。世界今天整场留在内存里，往回溯要么恢复最近的一份快照、只重放尾段，要么在
    #   自证不过时把世界丢掉、点名重建 —— 两条路都在读数里。换形后判的还是同一件事的新答案：这一次后退走了哪条路、
    #   它自报的代价与它重放的帧数对得上，而"同一帧仍是同一份字节"那条没有动。不弱化：--world-snapshots=off 那一臂
    #   把今天之前的行为原样放回来，姿态水印逐位相同，差别只在账上 —— 那正是这条判据判的东西。
    #   这一条世界（tda 的 miku）现在走的是"留在快照上"那条路：快照把接触对与 broadphase 一起放回去之后它自证
    #   通过，所以原来那句"miku 走兜底"不再成立，而重建那一半仍由下面那条用例的 off 臂判（它点名 no-snapshot）。
    def test_a_backwards_scrub_takes_one_of_the_two_named_paths(self):
        last = self.data["requests"][-1]
        reason = last["world_rebuild_reason"]
        self.assertIn(reason, TWO_PATHS, last)
        self.assertEqual(self.data["rewinds"], 0 if reason == "none" else 1, self.data.get("log"))
        if reason == "none":
            #   世界留在原地：它被放回最近的一份快照，重放的帧数就是尾段。
            self.assertFalse(last["rewound"], "the request does not report the rebuild: %r" % last)
            self.assertGreaterEqual(last["world_restored_frame"], 0, last)
            self.assertEqual(last["world_restored_frame"] + last["world_replayed"], last["frame"], last)
            self.assertLessEqual(last["world_replayed"], self.data["world_snapshot_interval"], last)
            self.assertEqual(evaluations_delta(self.data), last["world_replayed"],
                             "the export path did not replay exactly the tail after the snapshot (it evaluated %d "
                             "frames)" % evaluations_delta(self.data))
        else:
            #   这条世界没能在快照上自证：世界被丢掉、从起始帧重来一次，读数点名了为什么。
            self.assertTrue(last["rewound"], "the request does not report the rebuild: %r" % last)
            self.assertEqual(last["world_restored_frame"], -1, last)
            self.assertEqual(last["world_replayed"], 0, last)
        #   重建那一半的入口今天是这条 off 臂：同一个后退、同一个世界，只是不让它留快照。
        off = self.off["requests"][-1]
        self.assertEqual(off["world_rebuild_reason"], "no-snapshot",
                         "the run with the snapshots off does not name the rebuild it took: %r" % off)
        self.assertEqual(self.off["rewinds"], 1, self.off.get("log"))
        self.assertEqual(off["world_restored_frame"], -1, off)
        self.assertEqual(off["world_replayed"], 0, off)
        self.assertEqual(last["world_frame_before"], BACKWARDS_FROM, last)
        self.assertEqual(last["world_frame_after"], BACKWARDS_TO, last)

    def test_the_rewound_frame_is_the_same_frame_as_a_direct_scrub(self):
        self.assertEqual(poses(self.data)[-1], poses(self.direct)[-1],
                         "after the rewind the same frame number gave other bytes: the snapshot path did not "
                         "reproduce a first pass")
        self.assertEqual(poses(self.off)[-1], poses(self.data)[-1],
                         "turning the snapshots off changed the bytes: the account is not the only difference")
        if self.data["requests"][-1]["world_rebuild_reason"] == "none":
            self.assertGreater(evaluations_delta(self.off), evaluations_delta(self.data),
                               "the run with the snapshots off replayed no more frames than the snapshot run (%d vs"
                               " %d): the two arms are not the two rewinds this criterion compares"
                               % (evaluations_delta(self.off), evaluations_delta(self.data)))

    def test_the_realtime_path_does_not_rebuild_when_the_scrub_goes_backwards(self):
        self.assertEqual(self.rt["world_start"], "current-state", self.rt["world_start"])
        self.assertEqual(reasons(self.rt), ["none"] * len(self.rt["requests"]), reasons(self.rt))
        self.assertEqual(self.rt["rewinds"], 0, self.rt.get("log"))
        self.assertEqual([r["world_restored_frame"] for r in self.rt["requests"]], [-1, -1],
                         "the real-time path restored a snapshot: it keeps the world it has, it does not go back")
        self.assertEqual(evaluations_delta(self.rt), 1,
                         "a backwards scrub on the real-time path evaluated more than the target frame")
        self.assertNotEqual(poses(self.rt)[-1], poses(self.data)[-1],
                            "the real-time path reproduced the export path bytes: the world did not keep going")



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
    #   票 08 改形：原来选第 0 根骨（操作中心）改 py。它名下没有刚体也没有宿主骨在它之下，"物理没被碰到"
    #   的编辑今天留住世界，同一帧重跑那条判定不再经过这一臂。换成一根挂着刚体的骨（index 11，上半身）改
    #   rz（那根骨不许平移）：这一臂仍然是一次碰得到物理的编辑，仍然要求" == 从该帧起跑的会话"且
    #   " != 导出那一臂"。
    "session_call('select_bone', index=11)",
    "session_call('set_frame', frame=frame)",
    "session_call('dump_bones', output=os.path.join(out, tag + '-before.jsonl'))",
    "session_call('edit_pose', component='rz', value=1.0)",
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
        for arm in (cls.rt, cls.ex, cls.here):
            assert arm["proc"].returncode == 0, text_of(arm["proc"])
        print("[T111] same-frame-rerun: rt %s | export %s | real-time seeded at that frame %s"
              % (cls.rt["after_sha256"][:16], cls.ex["after_sha256"][:16],
                 cls.here["after_sha256"][:16]))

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

    #   改形（票 21）：原来判"实时预览在同帧编辑之后把世界丢掉、按它站着的那一帧重新播种"
    #   （rt.after == here.after）。那条判断今天只属于导出预览：实时预览带着它已有的世界往前，
    #   同一帧上的编辑只是把这一帧再算一遍（理由与 rewinds 由 test_351 的器械读数判）。改成判同一个
    #   字节事实的另一面：编辑之后的实时那一帧不等于"从这一帧起跑的会话"那一份 = 它没有被重新播种；
    #   也不等于导出那条从起始帧重放下来的世界。为什么不是弱化：原来那个等号与现在这个不等号判的是
    #   同一件事（有没有按该帧重新播种），而"编辑看得见"由上面 test_the_edit_is_visible_on_every_arm 守着。
    def test_the_realtime_world_keeps_the_state_it_carries_after_the_edit(self):
        self.assertNotEqual(self.rt["after_sha256"], self.here["after_sha256"],
                            "after the edit the real-time frame is the world of a session that starts at the "
                            "frame it stands on: the world was re-seeded on that frame (the same-frame rerun "
                            "belongs to the export preview only)")
        self.assertNotEqual(self.rt["after_sha256"], self.ex["after_sha256"],
                            "the real-time path produced the export path bytes after the edit")

    #   删掉的一条（票 21）：test_weakening_this_one_judgment_is_red_and_names_what_it_judged。它原来判
    #   "$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT=same-frame-rerun 把那次重新播种拿掉"（削弱那一臂的字节
    #   与"从该帧起跑的会话"不同）。同帧重跑只属于导出预览之后，这条削弱在实时预览上没有东西可拿：
    #   削弱臂与不削弱臂的字节逐位相同，那条判据于是答不出"产品换一种同样正确的写法它还绿吗"。原来的覆盖
    #   换成两条：读数那一半由 test_351（理由 none、rewinds 0）与 test_352（产品级注入
    #   $MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE=1 把那次重跑放回来，351 必红）判；字节那一半由上面
    #   那条 test_the_realtime_world_keeps_the_state_it_carries_after_the_edit 判。重新立的条件：
    #   same-frame-rerun 这条理由重新在两条预览之一上由产品自己驱动得到（导出预览里 follow_the_current_model
    #   那一支，今天没有判据走它）。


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


