#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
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

# 注入是判据的自变量：这一次运行必须从没有注入出发，否则读到的读数不是产品自己的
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
    # 盘上那些字节的 sha256 只算字节，不做行尾归一化
    return hashing.sha256_file(path)


def timeline_dump(name, *argv, **kwargs):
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
    return data["requests"][-1]["evaluations"] - data["requests"][0]["evaluations"]


def warned(data, code):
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


    def test_the_run_says_which_one_is_in_effect(self):
        self.assertEqual(self.rt["preview"], PREVIEW_REALTIME, self.rt["preview"])
        self.assertEqual(self.rt["world_start"], WORLD_CURRENT_STATE, self.rt["world_start"])
        self.assertEqual(self.ex["preview"], PREVIEW_EXPORT, self.ex["preview"])
        self.assertEqual(self.ex["world_start"], WORLD_START_FRAME, self.ex["world_start"])

    def test_the_default_is_the_export_path(self):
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
        # 世界的起点是看的方式，不是编辑数据，所以它不进工程文件，也不与 --project-load 互斥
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
        self.assertNotEqual(digests(self.rt)[-1], digests(self.rt_forward)[0],
                            "the real-time path gave the same bytes at frame %d whether it walked there "
                            "forwards or scrubbed back to it (%s): the world did not keep its history"
                            % (BACKWARDS_TO, digests(self.rt)[-1][:16]))
        self.assertEqual(digests(self.ex)[-1], digests(self.ex_forward)[0],
                         "the export path gave different bytes at frame %d depending on how it got there "
                         "(%s vs %s): that copy is defined as reproducible"
                         % (BACKWARDS_TO, digests(self.ex)[-1][:16], digests(self.ex_forward)[0][:16]))
        self.assertNotEqual(digests(self.rt)[0], digests(self.ex)[0],
                            "the real-time copy and the export copy came out the same at frame %d (%s): one of "
                            "the two is not doing what it says (the real-time world carries no seed transient)"
                            % (BACKWARDS_FROM, digests(self.rt)[0][:16]))

    def test_the_realtime_readings_repeat_run_to_run(self):
        self.assertEqual(digests(self.rt_again), digests(self.rt))
        self.assertEqual([(r["evaluations"], r["world_frame_before"], r["world_frame_after"], r["rewound"])
                          for r in self.rt_again["requests"]],
                         [(r["evaluations"], r["world_frame_before"], r["world_frame_after"], r["rewound"])
                          for r in self.rt["requests"]])
        self.assertEqual(self.rt_again["rewinds"], self.rt["rewinds"])


class TheEditTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.rt = edit_arm("edit-rt", preview=PREVIEW_REALTIME)
        cls.ex = edit_arm("edit-ex", preview=PREVIEW_EXPORT)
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
        self.assertTrue(self.rt["before_sha256"] and self.ex["before_sha256"], "the bone exit wrote nothing")
        self.assertNotEqual(self.rt["before_sha256"], self.ex["before_sha256"],
                            "the real-time copy and the export copy came out the same before the edit: one of "
                            "the two paths is not doing what it says (the real-time world carries no seed "
                            "transient, the export one runs the profile's pre-roll)")

    def test_the_reference_arm_is_not_trivially_the_same_world(self):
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
        self.assertEqual(self.rt["after_sha256"], self.here["after_sha256"],
                         "after the edit the real-time world is not the world of a session that starts at the "
                         "frame it stands on: the world was sent back to the start frame and replayed")
        self.assertNotEqual(self.rt["after_sha256"], self.ex["after_sha256"],
                            "the real-time path produced the export path's bytes after the edit: the world was "
                            "sent back to the start frame and replayed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
