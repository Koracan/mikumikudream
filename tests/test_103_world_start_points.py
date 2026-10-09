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
import hashlib
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from ground_truth import require_lamb, require_miku  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t103-world-start-points")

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

session = mmdm.session
out = os.environ["T103_DIR"]
tag = os.environ["T103_TAG"]
frame = int(os.environ["T103_FRAME"])

# 顺序：先选骨（这一步会把这个会话挪到 gizmo 会话自己那一帧上），再站到要看的那一帧。
session.select_bone(0)
state = session.set_frame(frame)
print("[t103] frame=%s" % (state["frame"],))

before = os.path.join(out, tag + "-before.jsonl")
after = os.path.join(out, tag + "-after.jsonl")
session.dump_bones(before)
edit = session.edit_pose("py", 1.0)
print("[t103] edit frame=%s undo_depth=%s bone=%s"
      % (edit["frame"], edit["undo_depth"], edit["selected_bone_name"]))
session.dump_bones(after)
print("[t103] before=%s after=%s" % (os.path.getsize(before), os.path.getsize(after)))
'''


def run_gui(*argv, **kwargs):
    timeout = kwargs.pop("timeout", 1800)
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
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)


def os_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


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
    proc = run_gui(*full, env=kwargs.pop("env", None), timeout=kwargs.pop("timeout", 1800))
    if kwargs:
        raise TypeError("timeline_dump got surplus keyword arguments: %r" % (kwargs,))
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def fingerprints(data):
    return [request["frames"]["fingerprint"] for request in data["requests"]]


def evaluations_delta(data):
    """最后一条请求**自己**做了几次求值（两条累计读数相减）。"""
    return data["requests"][-1]["evaluations"] - data["requests"][0]["evaluations"]


def warned(data, code):
    """这一跑有没有发出**那一条具名**警告（读名字，不读散文）。"""
    return code in data["warn_codes"]


def describe(data):
    rows = []
    for request in data["requests"]:
        rows.append("frame=%d evaluations=%d world=%d->%d rewound=%s cache=%s fingerprint=%s"
                    % (request["frame"], request["evaluations"], request["world_frame_before"],
                       request["world_frame_after"], request["rewound"], request["cache"],
                       request["frames"]["fingerprint"][:16]))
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
    proc = run_gui(*argv, env={"T103_DIR": TMP, "T103_TAG": name, "T103_FRAME": "20"}, timeout=1800)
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
        for proc, data in ((cls.proc_rt, cls.rt), (cls.proc_rt_again, cls.rt_again),
                           (cls.proc_ex, cls.ex), (cls.proc_default, cls.default)):
            assert proc.returncode == 0 and data is not None, text_of(proc)
        print("[T103] real-time   : %s" % describe(cls.rt))
        print("[T103] real-time #2: %s" % describe(cls.rt_again))
        print("[T103] export      : %s" % describe(cls.ex))
        print("[T103] default     : %s" % describe(cls.default))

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
        self.assertEqual(fingerprints(self.default), fingerprints(self.ex),
                         "the default run is not the export path any more: %s"
                         % [(a[:16], b[:16]) for a, b in zip(fingerprints(self.default),
                                                              fingerprints(self.ex))])
        self.assertEqual((self.default["rewinds"], [r["evaluations"] for r in self.default["requests"]]),
                         (self.ex["rewinds"], [r["evaluations"] for r in self.ex["requests"]]),
                         "the default run and the export run do not agree on what the world did")

    def test_a_name_that_is_not_one_of_the_two_is_refused_and_nothing_is_done(self):
        product = os_path("refused.json")
        rm(product)
        proc = run_gui("timeline_dump", "--output", product, "--model", require_miku(),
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
        #   两条路的**第一段**是同一次连续跑（同一个世界、同一批字节）——这是控制组。
        self.assertEqual(fingerprints(self.rt)[:-1], fingerprints(self.ex)[:-1],
                         "the two paths already differ before the backwards scrub: %s"
                         % [(a[:16], b[:16]) for a, b in zip(fingerprints(self.rt),
                                                              fingerprints(self.ex))])
        #   往回擦之后，同一个帧号给出的是**另一份**字节：世界带着它自己的历史继续走了。
        self.assertNotEqual(fingerprints(self.rt)[-1], fingerprints(self.ex)[-1],
                            "the real-time path produced the export path's bytes at frame %d, so the world did "
                            "not keep going (both are %s)"
                            % (BACKWARDS_TO, fingerprints(self.rt)[-1][:16]))

    def test_the_realtime_readings_repeat_run_to_run(self):
        #   实时预览**不可复现**的定义是「与到达这一帧的路径无关」不成立，不是「每次跑都不一样」：
        #   同一串请求下这条路给出的每一个数都是确定的（这条臂量的是这件事，不是墙钟）。
        self.assertEqual(fingerprints(self.rt_again), fingerprints(self.rt))
        self.assertEqual([(r["evaluations"], r["world_frame_before"], r["world_frame_after"], r["rewound"])
                          for r in self.rt_again["requests"]],
                         [(r["evaluations"], r["world_frame_before"], r["world_frame_after"], r["rewound"])
                          for r in self.rt["requests"]])
        self.assertEqual(self.rt_again["rewinds"], self.rt["rewinds"])


class TheEditTest(unittest.TestCase):
    """改一次编辑数据之后：世界不回到起始帧，而这次改动要看得见。

    三条臂，同一串会话命令，只差 --preview / --start：

    * 实时（起始帧 0）与导出（起始帧 0）：改之前那份读数必须**逐字节相同**（同一串命令、同一个世界）
      —— 这是控制组；改之后那两份读数必须不同（实时那条路没有把世界送回起始帧重放）。
    * 「起始帧 = 20 的导出」那一臂：改完之后它与**实时**那一臂逐字节相同 ⇒ 实时那条路上这次编辑之后的
      世界就是"站在那一帧上起跑"的那个世界（它停在原地，没有被送回起始帧）。
    * 前后相比必须变 ⇒ 这次编辑**看得见**（三条臂都判，否则「看得见」可以靠某一条的巧合过掉）。

    说清的边界：步进器自己那条「同一帧号再来一次而世界已经走过」的判据在两条路上**都还在**，所以编辑
    之后世界被重建的那一下不是本判据在判的事 —— 本判据判的是「这条路有没有把世界送回起始帧重放」。
    """

    @classmethod
    def setUpClass(cls):
        cls.rt = edit_arm("edit-rt", preview=PREVIEW_REALTIME)
        cls.ex = edit_arm("edit-ex", preview=PREVIEW_EXPORT)
        cls.here = edit_arm("edit-here", preview=PREVIEW_EXPORT, start=20)
        for arm in (cls.rt, cls.ex, cls.here):
            assert arm["proc"].returncode == 0, text_of(arm["proc"])
        print("[T103] edit arm real-time (start  0): before=%s after=%s"
              % (cls.rt["before_sha256"][:16], cls.rt["after_sha256"][:16]))
        print("[T103] edit arm export    (start  0): before=%s after=%s"
              % (cls.ex["before_sha256"][:16], cls.ex["after_sha256"][:16]))
        print("[T103] edit arm export    (start 20): before=%s after=%s"
              % (cls.here["before_sha256"][:16], cls.here["after_sha256"][:16]))

    def test_the_control_arm_is_the_same_world_before_the_edit(self):
        self.assertTrue(self.rt["before_sha256"], "the bone exit wrote nothing")
        self.assertEqual(self.rt["before_sha256"], self.ex["before_sha256"],
                         "the two paths are not the same world before the edit, so comparing them after it "
                         "would not mean anything")

    def test_the_edit_is_visible_afterwards(self):
        for name, arm in (("real-time", self.rt), ("export", self.ex), ("start 20", self.here)):
            with self.subTest(arm=name):
                self.assertNotEqual(arm["after_sha256"], arm["before_sha256"],
                                    "%s: the frame still holds the bytes from before the edit, so the edit is not "
                                    "visible (that is the pre-edit pose handed back)" % name)

    def test_an_edit_does_not_send_the_world_back_to_the_start_frame(self):
        self.assertNotEqual(self.rt["after_sha256"], self.ex["after_sha256"],
                            "the real-time path produced the export path's bytes after the edit: the world was "
                            "sent back to the start frame and replayed")
        self.assertEqual(self.rt["after_sha256"], self.here["after_sha256"],
                         "after the edit the real-time world is neither the export replay's nor the world of a "
                         "session that starts at the frame it stands on")


if __name__ == "__main__":
    unittest.main(verbosity=2)
