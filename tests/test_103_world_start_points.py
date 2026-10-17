#!/usr/bin/env python3
"""世界的两个起点，以及那条缝只划在一处。

判的是**行为与读数**，读数全部从**一次真跑**里取（timeline_dump 的 JSON 报告、以及脚本入口在同一个会话上
写出来的骨矩阵），不读源码。

两个起点：

* **导出预览**（`--preview export`，也是所有入口的缺省）：世界从起始帧连续跑到你那一帧，往回擦就是重建。
  于是「这一帧的字节只由帧号决定」，帧缓存可以按帧号作答。
* **实时预览**（`--preview real-time`）：世界带着此刻的状态继续走，往回擦**不重置**它。

每一条判据都配了**反向的那条臂**（同一串请求、只差 `--preview` 一个词），两条臂互为反证：把实时那条路改回
「向后即重置」，实时那条臂立刻红；把导出那条路改成「从当前状态继续」，导出那条臂立刻红。另外两条断言把
「那一个答案」钉在报告里：报告要说出**问了什么**（preview）与**答了什么**（world_start）。

预置前提：真资产 miku.pmx + lamb-long.vmd（缺 ⇒ 红，不是 skip —— 这一族判的是产品，不是工具链）。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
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

import tmp_root

TMP = tmp_root.tmp_dir("t103-world-start-points")
CLI = os.path.join(ROOT, "build", "mmdm.exe")

PREVIEW_EXPORT = "export"
PREVIEW_REALTIME = "real-time"
WORLD_START_FRAME = "start-frame"
WORLD_CURRENT_STATE = "current-state"

BACKWARDS_FROM = 40
BACKWARDS_TO = 3

# 注入是判据的自变量：这一次运行必须从「没有注入」出发，否则读到的读数不是产品自己的。
INJECT_ENV = ("MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_TIMELINE_WRITE_EDIT",
              "MMDM_TIMELINE_SHRINK_LAST_FRAME")

EDIT_SCRIPT = r'''
import os
import mmdm


def session_call(name, **params):
    return mmdm.invoke_operator(name, **params)["data"]


out = os.environ["T103_DIR"]
tag = os.environ["T103_TAG"]
frame = int(os.environ["T103_FRAME"])

# 顺序：先选骨（这一步会把这个会话挪到 gizmo 会话自己那一帧上），再站到要看的那一帧。
session_call("select_bone", index=0)
state = session_call("set_frame", frame=frame)
print("[t103] frame=%s" % (state["frame"],))

before = os.path.join(out, tag + "-before.jsonl")
after = os.path.join(out, tag + "-after.jsonl")
session_call("dump_bones", output=before)
edit = session_call("edit_pose", component="py", value=1.0)
print("[t103] edit frame=%s undo_depth=%s bone=%s"
      % (edit["frame"], edit["undo_depth"], edit["selected_bone_name"]))
session_call("dump_bones", output=after)
print("[t103] before=%s after=%s" % (os.path.getsize(before), os.path.getsize(after)))
'''


def run_gui(*argv, **kwargs):
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui got surplus keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in INJECT_ENV:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def run_cli(*argv, **kwargs):
    """起一次命令行那个程序（mmdm.exe 不链 Qt，所以它一次窗口冷启都不占）：时间轴那条读数走这一条缝。"""
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("%s is missing; build it: mise run build" % CLI)
    env = dict(os.environ)
    for name in INJECT_ENV:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)


def os_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def sha256_file(path):
    #   盘上那些字节的 sha256（唯一一份实现在 tools/hashing.py；只算字节，不做行尾归一化）。
    return hashing.sha256_file(path)


def timeline_dump(name, *argv, **kwargs):
    """一次 timeline_dump：那一跑自己的 JSON 报告就是这里的唯一读数来源。"""
    path = os_path(name + ".json")
    rm(path)
    model = kwargs.pop("model", require_miku())
    motion = kwargs.pop("motion", require_lamb())
    full = ["timeline_dump", "--output", path]
    if model:
        full += ["--model", model]
    if motion:
        full += ["--motion", motion]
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


def evaluations_delta(data):
    """最后一条请求**自己**做了几次求值（两条累计读数相减）。"""
    return data["requests"][-1]["evaluations"] - data["requests"][0]["evaluations"]


def warned(data, code):
    """这一跑有没有发出**那一条具名**警告（读名字，不读散文）。"""
    return code in data["warn_codes"]


def describe(data):
    rows = []
    for request in data["requests"]:
        rows.append("frame=%d evaluations=%d world=%d->%d rewound=%s cache=%s digest=%s"
                    % (request["frame"], request["evaluations"], request["world_frame_before"],
                       request["world_frame_after"], request["rewound"], request["cache"],
                       request["frames"]["digest"][:16]))
    return ("preview=%s world_start=%s rewinds=%d evaluations=%d cache_hits=%d warn_codes=%s | %s"
            % (data["preview"], data["world_start"], data["rewinds"], data["evaluations"],
               data["cache_hits"], data["warn_codes"], " ; ".join(rows)))


def edit_arm(name, *, preview, start=None):
    """脚本入口的一条臂：在同一个会话上「站到第 N 帧 → 读一份骨矩阵 → 改一个分量 → 再读一份」。

    读数就是那两份文件（这个会话的求值器此刻算出来的每骨世界矩阵）—— 一次真跑写下来的东西。
    """
    script = os_path("edit-script.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(EDIT_SCRIPT)
    argv = ["python", "--script", script, "--model", require_miku(), "--motion", require_lamb(),
            "--preview", preview]
    if start is not None:
        argv += ["--start", str(start)]
    proc = run_gui(*argv, env={"T103_DIR": TMP, "T103_TAG": name, "T103_FRAME": "20"})
    before = os_path(name + "-before.jsonl")
    after = os_path(name + "-after.jsonl")
    return {"proc": proc, "before": before, "after": after,
            "before_sha256": sha256_file(before) if os.path.isfile(before) else "",
            "after_sha256": sha256_file(after) if os.path.isfile(after) else ""}


class TheTwoStartingPointsTest(unittest.TestCase):
    """往回擦到同一帧、以及报告里那个答案：两条臂互为正反两面。"""

    @classmethod
    def setUpClass(cls):
        cls.proc_rt, cls.rt = timeline_dump("rt", "--preview", PREVIEW_REALTIME,
                                            "--scrub", "%d,%d" % (BACKWARDS_FROM, BACKWARDS_TO))
        cls.proc_rt_again, cls.rt_again = timeline_dump("rt-again", "--preview", PREVIEW_REALTIME,
                                                        "--scrub", "%d,%d" % (BACKWARDS_FROM, BACKWARDS_TO))
        cls.proc_ex, cls.ex = timeline_dump("ex", "--preview", PREVIEW_EXPORT,
                                            "--scrub", "%d,%d" % (BACKWARDS_FROM, BACKWARDS_TO))
        cls.proc_default, cls.default = timeline_dump("default",
                                                      "--scrub", "%d,%d" % (BACKWARDS_FROM, BACKWARDS_TO))
        #   两条"**一路往前跑到这一帧**"的臂（同一份建法、同一个世界，只是走法不同）：它们是"往后擦到这一帧"
        #   那两条读数的参照 —— 实时那份与导出那份**不是同一份世界**（实时那份没有播种暂态，见规格 §二），
        #   所以"世界真的接着走了"不能再拿另一条预览当参照，只能拿**同一条路**往前走一次当参照。
        cls.proc_rt_forward, cls.rt_forward = timeline_dump("rt-forward", "--preview", PREVIEW_REALTIME,
                                                            "--scrub", str(BACKWARDS_TO))
        cls.proc_ex_forward, cls.ex_forward = timeline_dump("ex-forward", "--preview", PREVIEW_EXPORT,
                                                            "--scrub", str(BACKWARDS_TO))
        for proc, data in ((cls.proc_rt, cls.rt), (cls.proc_rt_again, cls.rt_again),
                           (cls.proc_ex, cls.ex), (cls.proc_default, cls.default),
                           (cls.proc_rt_forward, cls.rt_forward), (cls.proc_ex_forward, cls.ex_forward)):
            assert proc.returncode == 0 and data is not None, text_of(proc)
        print("[T103] real-time   : %s" % describe(cls.rt))
        print("[T103] real-time #2: %s" % describe(cls.rt_again))
        print("[T103] export      : %s" % describe(cls.ex))
        print("[T103] default     : %s" % describe(cls.default))
        print("[T103] real-time forward to frame %d: %s" % (BACKWARDS_TO, describe(cls.rt_forward)))
        print("[T103] export forward to frame %d   : %s" % (BACKWARDS_TO, describe(cls.ex_forward)))

    # ---- 那一个答案要读得出来 ----

    def test_the_run_says_which_one_is_in_effect(self):
        self.assertEqual(self.rt["preview"], PREVIEW_REALTIME, self.rt["preview"])
        self.assertEqual(self.rt["world_start"], WORLD_CURRENT_STATE, self.rt["world_start"])
        self.assertEqual(self.ex["preview"], PREVIEW_EXPORT, self.ex["preview"])
        self.assertEqual(self.ex["world_start"], WORLD_START_FRAME, self.ex["world_start"])

    def test_the_default_is_the_export_path(self):
        #   缺省**不是**第二个起点：不给 --preview 的那一跑与点名 export 的那一跑逐条读数相同。
        self.assertEqual(self.default["preview"], PREVIEW_EXPORT, self.default["preview"])
        self.assertEqual(self.default["world_start"], WORLD_START_FRAME, self.default["world_start"])
        self.assertEqual(digests(self.default), digests(self.ex),
                         "the default run is not the export path any more: %s"
                         % [(a[:16], b[:16]) for a, b in zip(digests(self.default),
                                                              digests(self.ex))])
        self.assertEqual((self.default["rewinds"], [r["evaluations"] for r in self.default["requests"]]),
                         (self.ex["rewinds"], [r["evaluations"] for r in self.ex["requests"]]),
                         "the default run and the export run do not agree on what the world did")

    def test_a_name_that_is_not_one_of_the_two_is_refused_and_nothing_is_done(self):
        product = os_path("refused.json")
        rm(product)
        proc = run_cli("timeline_dump", "--output", product, "--model", require_miku(),
                       "--scrub", "3", "--preview", "realtime")
        blob = text_of(proc)
        print("[T103] bad --preview value: rc=%d text=%s" % (proc.returncode, blob.strip()[:200]))
        self.assertEqual(proc.returncode, 2,
                         "a --preview value that is not one of the two was not refused: %s" % blob)
        self.assertIn("--preview", blob)
        self.assertIn("realtime", blob, "the refusal has to name the value it got: %s" % blob)
        self.assertEqual(proc.stdout, "", "a refusal means nothing was done: %s" % proc.stdout)
        self.assertFalse(os.path.isfile(product), "the refused run left a product behind")

    def test_the_mode_is_not_inside_the_project_file(self):
        #   世界的起点是「看的方式」，不是编辑数据 ⇒ 它不进工程文件，也不与 --project-load 互斥：
        #   同一份工程配两种预览都必须开得起来（否则「拿一份可复现读数」就只剩一条路）。
        project = os_path("mode-not-in-file.project.json")
        rm(project)
        proc_save, _ = timeline_dump("mode-save-project", "--project-save", project, "--scrub", "3")
        self.assertEqual(proc_save.returncode, 0, text_of(proc_save))
        self.assertTrue(os.path.isfile(project), "the project file was not written")
        for preview, wanted in ((PREVIEW_REALTIME, WORLD_CURRENT_STATE),
                                (PREVIEW_EXPORT, WORLD_START_FRAME)):
            with self.subTest(preview=preview):
                proc, data = timeline_dump("mode-from-project-" + preview, "--project-load", project,
                                           "--preview", preview, "--scrub", "3", model="", motion="")
                print("[T103] project-load + --preview %s: rc=%d world_start=%s"
                      % (preview, proc.returncode, (data or {}).get("world_start")))
                self.assertEqual(proc.returncode, 0, text_of(proc))
                self.assertEqual(data["world_start"], wanted, data["world_start"])

    # ---- 往回擦：世界重不重建、世界有没有接着走 ----

    def test_realtime_does_not_rebuild_the_world_when_the_scrub_goes_backwards(self):
        data = self.rt
        self.assertEqual(data["world_start"], WORLD_CURRENT_STATE)
        self.assertEqual(data["rewinds"], 0,
                         "a backwards scrub in the real-time preview rebuilt the world: %s" % data["rewinds"])
        self.assertFalse(warned(data, "timeline.rewind_not_reported"),
                         "the real-time preview reported 'the world kept running with the previous segment's "
                         "history' as a fault; this run warned: %s" % data["warn_codes"])
        last = data["requests"][-1]
        self.assertEqual([last["world_frame_before"], last["world_frame_after"]],
                         [BACKWARDS_FROM, BACKWARDS_TO], last)
        self.assertFalse(last["rewound"], "the backwards request claims the world was rebuilt")
        self.assertEqual(evaluations_delta(data), 1,
                         "a backwards scrub evaluated more than the target frame itself (it evaluated %d frames)"
                         % evaluations_delta(data))
        self.assertFalse(any(request["frame_mismatch"] for request in data["requests"]),
                         "the same frame number gave other bytes and that was reported as a fault: %s"
                         % [request["frame"] for request in data["requests"] if request["frame_mismatch"]])
        self.assertEqual(self.proc_rt.returncode, 0, text_of(self.proc_rt))

    def test_export_rebuilds_the_world_when_the_scrub_goes_backwards(self):
        data = self.ex
        self.assertEqual(data["world_start"], WORLD_START_FRAME)
        self.assertGreaterEqual(data["rewinds"], 1, "the export path did not rebuild the world at all")
        last = data["requests"][-1]
        self.assertTrue(last["rewound"], "the export path scrubbed back without a rebuild")
        self.assertEqual(evaluations_delta(data), BACKWARDS_TO + 1,
                         "the export path did not re-run continuously from the start frame to the target "
                         "(it evaluated %d frames)" % evaluations_delta(data))

    def test_the_world_really_keeps_going(self):
        #   控制组：**同一条路、同一份建法**的两条走法 —— 一路往前跑到这一帧（世界从起始帧连续跑过来）
        #   vs 往后擦到这一帧（世界带着自己的历史继续走）。两者必须不同，否则"世界真的接着走了"读不出来。
        #   （从前这条控制组拿导出那一臂当参照；实时那份改成"没有播种暂态"之后，两条预览从第一帧起就是
        #   两份世界 —— 拿另一条预览当参照会让这条判据空转，见下面那条读数。）
        self.assertNotEqual(digests(self.rt)[-1], digests(self.rt_forward)[0],
                            "the real-time path gave the same bytes at frame %d whether it walked there "
                            "forwards or scrubbed back to it (%s): the world did not keep its history"
                            % (BACKWARDS_TO, digests(self.rt)[-1][:16]))
        #   导出那条路自己的可复现性照旧：往后擦到这一帧 = 往前跑到这一帧（同一个世界、同一批字节）。
        self.assertEqual(digests(self.ex)[-1], digests(self.ex_forward)[0],
                         "the export path gave different bytes at frame %d depending on how it got there "
                         "(%s vs %s): that copy is defined as reproducible"
                         % (BACKWARDS_TO, digests(self.ex)[-1][:16], digests(self.ex_forward)[0][:16]))
        #   两条预览**不是**同一份世界（实时那份没有播种暂态）—— 这正是上面那条控制组换了参照的原因。
        self.assertNotEqual(digests(self.rt)[0], digests(self.ex)[0],
                            "the real-time copy and the export copy came out the same at frame %d (%s): one of "
                            "the two is not doing what it says (the real-time world carries no seed transient)"
                            % (BACKWARDS_FROM, digests(self.rt)[0][:16]))

    def test_the_realtime_readings_repeat_run_to_run(self):
        #   实时预览**不可复现**的定义是「与到达这一帧的路径无关」不成立，不是「每次跑都不一样」：
        #   同一串请求下这条路给出的每一个数都是确定的（这条臂量的是这件事，不是墙钟）。
        self.assertEqual(digests(self.rt_again), digests(self.rt))
        self.assertEqual([(r["evaluations"], r["world_frame_before"], r["world_frame_after"], r["rewound"])
                          for r in self.rt_again["requests"]],
                         [(r["evaluations"], r["world_frame_before"], r["world_frame_after"], r["rewound"])
                          for r in self.rt["requests"]])
        self.assertEqual(self.rt_again["rewinds"], self.rt["rewinds"])


class TheEditTest(unittest.TestCase):
    """改一次编辑数据之后：世界不回到起始帧，而这次改动要看得见。

    三条臂，同一串会话上的动作，只差 --preview / --start：

    * 实时（起始帧 0）与导出（起始帧 0）：改之前那份读数**不是**同一批字节 —— 实时那份没有播种暂态
      （规格 §二），导出那份跑完 profile 的预滚，两条路从第一帧起就是两份世界。这条读数本身就是判据。
    * 「起始帧 = 20 的**实时**」那一臂（一个在那一帧被种下的实时世界）：改完之后它与**实时**那一臂逐字节
      相同 ⇒ 实时那条路上这次编辑之后的世界就是"站在那一帧上起跑"的那个世界（它停在原地，没有被送回
      起始帧重放）；而它与**导出**那一臂不同 ⇒ 那不是导出那条路的重放。
    * 前后相比必须变 ⇒ 这次编辑**看得见**（三条臂都判，否则「看得见」可以靠某一条的巧合过掉）。

    说清的边界：步进器自己那条「同一帧号再来一次而世界已经走过」的判据在两条路上**都还在**，所以编辑
    之后世界被重建的那一下不是本判据在判的事 —— 本判据判的是「这条路有没有把世界送回起始帧重放」。
    """

    @classmethod
    def setUpClass(cls):
        cls.rt = edit_arm("edit-rt", preview=PREVIEW_REALTIME)
        cls.ex = edit_arm("edit-ex", preview=PREVIEW_EXPORT)
        #   参照臂是**同一个世界的一份孪生**：一个在那一帧被种下的实时世界（同一条开场声明、第一次点名读
        #   就在那一帧）。它不能是导出那一臂 —— 那份世界带着预滚，与实时那份从第一帧起就不同。
        cls.here = edit_arm("edit-here", preview=PREVIEW_REALTIME, start=20)
        for arm in (cls.rt, cls.ex, cls.here):
            assert arm["proc"].returncode == 0, text_of(arm["proc"])
        print("[T103] edit arm real-time (start  0): before=%s after=%s"
              % (cls.rt["before_sha256"][:16], cls.rt["after_sha256"][:16]))
        print("[T103] edit arm export    (start  0): before=%s after=%s"
              % (cls.ex["before_sha256"][:16], cls.ex["after_sha256"][:16]))
        print("[T103] edit arm export    (start 20): before=%s after=%s"
              % (cls.here["before_sha256"][:16], cls.here["after_sha256"][:16]))

    def test_the_two_previews_are_two_worlds_from_the_first_frame(self):
        #   实时那份**没有播种暂态**（规格 §二），导出那份从起始帧跑完 profile 的预滚 ⇒ 两条路从第一帧起
        #   就是两份世界。这条读数也是上面那条判据为什么不能再拿导出那一臂当参照的原因。
        self.assertTrue(self.rt["before_sha256"] and self.ex["before_sha256"], "the bone exit wrote nothing")
        self.assertNotEqual(self.rt["before_sha256"], self.ex["before_sha256"],
                            "the real-time copy and the export copy came out the same before the edit: one of "
                            "the two paths is not doing what it says (the real-time world carries no seed "
                            "transient, the export one runs the profile's pre-roll)")

    def test_the_reference_arm_is_not_trivially_the_same_world(self):
        #   控制组：改之前，"从起始帧跑过来"那一份与"站在这一帧起跑"那一份**不是**同一批字节 ——
        #   否则改之后那句"等于站在这一帧起跑的那一份"是在空转。
        self.assertNotEqual(self.rt["before_sha256"], self.here["before_sha256"],
                            "the replayed world and the world seeded on that frame are the same before the "
                            "edit, so the equality after it would not mean anything")

    def test_the_edit_is_visible_afterwards(self):
        for name, arm in (("real-time", self.rt), ("export", self.ex), ("start 20", self.here)):
            with self.subTest(arm=name):
                self.assertNotEqual(arm["after_sha256"], arm["before_sha256"],
                                    "%s: the frame still holds the bytes from before the edit, so the edit is not "
                                    "visible (that is the pre-edit pose handed back)" % name)

    def test_an_edit_does_not_send_the_world_back_to_the_start_frame(self):
        #   实时那条路：改完之后世界在**它站的那一帧**上被重新种下 ⇒ 与"站在那一帧起跑的实时会话"逐字节相同
        #   （一个从起始帧重放 0..20 的世界给不出这一批字节）。
        self.assertEqual(self.rt["after_sha256"], self.here["after_sha256"],
                         "after the edit the real-time world is not the world of a session that starts at the "
                         "frame it stands on: the world was sent back to the start frame and replayed")
        #   而它也不是导出那条路的重放（那条路送回起始帧、带着预滚重跑 0..20）。
        self.assertNotEqual(self.rt["after_sha256"], self.ex["after_sha256"],
                            "the real-time path produced the export path's bytes after the edit: the world was "
                            "sent back to the start frame and replayed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
