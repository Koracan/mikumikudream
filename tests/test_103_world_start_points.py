#!/usr/bin/env python3
"""第四刀（票 07）：删掉的四条一条与 test_114_the_world_keeps_running 的"世界继续走"重复、一条是重复运行的确定性（test_15 判）、两条"两个预览是两个世界"的臂（test_116 判同一件事）。重新立的条件：世界起点这一路的两个世界从第一帧起就不同，而 test_116 的预览对不覆盖。"""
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
# 票 08 改形：原来选第 0 根骨（操作中心）、改它的 py。那根骨名下没有刚体、也没有宿主骨挂在它下面，于是
# "物理没被碰到"的编辑今天留住世界、不再把世界从起始帧重来——而这一臂要判的是同一帧重跑那条判定。换成一根
# 挂着刚体的骨（index 11，上半身）改它的 rz：这一次编辑照旧碰得到物理，判定照旧跑在那条路上（那根骨不许平移，
# 只许转，所以改的是旋转）。为什么不是弱化：仍然是一次真写的编辑、一个撤销事务，仍然要求"编辑之后 == 从该帧
# 起跑的会话"并且" != 导出那一臂"。
session_call("select_bone", index=11)
state = session_call("set_frame", frame=frame)
print("[t103] frame=%s" % (state["frame"],))

before = os.path.join(out, tag + "-before.jsonl")
after = os.path.join(out, tag + "-after.jsonl")
session_call("dump_bones", output=before)
edit = session_call("edit_pose", component="rz", value=1.0)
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


#   同一帧的三条路要交出同一份读数：这里比的是每一帧的姿态水印（廉价水印，默认路径上仍然算），
#   它随求值变，所以"两条路算出同样的字节"仍然由内容说话，而不是由身份自证。
def pose_watermarks(data):
    return [request["pose_sha256"] for request in data["requests"]]


def evaluations_delta(data):
    return data["requests"][-1]["evaluations"] - data["requests"][0]["evaluations"]


def warned(data, code):
    return code in data["warn_codes"]


def describe(data):
    #   票 06 起这一行多两格：世界站在哪一帧是它自己那一格（命中之后它与请求的那一帧可以不同），
    #   而"世界站在这一帧上"只是它的投影 —— 证据行把它写出来，免得读的人把两者当成一件事。
    rows = []
    for request in data["requests"]:
        rows.append("frame=%d evaluations=%d world=%d->%d stands=%s rewound=%s cache=%s pose=%s"
                    % (request["frame"], request["evaluations"], request["world_frame_before"],
                       request["world_frame_after"], request.get("world_stands_on_the_frame"),
                       request["rewound"], request["cache"], str(request["pose_sha256"])[:16]))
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


    def test_the_default_is_the_export_path(self):
        self.assertEqual(self.default["preview"], PREVIEW_EXPORT, self.default["preview"])
        self.assertEqual(self.default["world_start"], WORLD_START_FRAME, self.default["world_start"])
        self.assertEqual(pose_watermarks(self.default), pose_watermarks(self.ex),
                         "the default run is not the export path any more: %s"
                         % [(str(a)[:16], str(b)[:16]) for a, b in zip(pose_watermarks(self.default),
                                                                        pose_watermarks(self.ex))])
        self.assertEqual((self.default["rewinds"], [r["evaluations"] for r in self.default["requests"]]),
                         (self.ex["rewinds"], [r["evaluations"] for r in self.ex["requests"]]),
                         "the default run and the export run do not agree on what the world did")


    def test_realtime_does_not_rebuild_the_world_when_the_scrub_goes_backwards(self):
        data = self.rt
        self.assertEqual(data["world_start"], WORLD_CURRENT_STATE)
        self.assertEqual(data["rewinds"], 0,
                         "a backwards scrub in the real-time preview rebuilt the world: %s" % data["rewinds"])
        last = data["requests"][-1]
        self.assertEqual([last["world_frame_before"], last["world_frame_after"]],
                         [BACKWARDS_FROM, BACKWARDS_TO], last)
        self.assertFalse(last["rewound"], "the backwards request claims the world was rebuilt")
        #   票 09 改形：这里原来判"实时预览没有把'世界带着上一段的历史继续跑'报成故障"（那条警告今天没有产出者，
        #   留下的一句是空的）。换形后判世界自己的账：这条预览既没有恢复快照、也没有重放尾段 —— 它只是把世界
        #   留在原地。为什么不弱化：原来拦的是"这条预览不该重建世界"，那件事仍由 rewinds 与上面那三行判。
        self.assertEqual(last["world_restored_frame"], -1,
                         "the real-time preview put the world back on a snapshot: %r" % (last,))
        self.assertEqual(last["world_replayed"], 0,
                         "the real-time preview replayed a tail: %r" % (last,))
        self.assertEqual(data["world_snapshots"], 0,
                         "the real-time preview kept world snapshots it can never use: %d" % data["world_snapshots"])
        self.assertEqual(evaluations_delta(data), 1,
                         "a backwards scrub evaluated more than the target frame itself (it evaluated %d frames)"
                         % evaluations_delta(data))
        self.assertEqual(self.proc_rt.returncode, 0, text_of(self.proc_rt))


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

    def test_the_edit_is_visible_afterwards(self):
        for name, arm in (("real-time", self.rt), ("export", self.ex), ("start 20", self.here)):
            with self.subTest(arm=name):
                self.assertNotEqual(arm["after_sha256"], arm["before_sha256"],
                                    "%s: the frame still holds the bytes from before the edit, so the edit is not "
                                    "visible (that is the pre-edit pose handed back)" % name)

    #   改形（票 21）：原来判"实时预览在同帧编辑之后等于一个以该帧为起点的会话"（rt.after == here.after）。
    #   那条字节事实由开场那一次同帧重跑生产出来，而这一票把实时预览的同帧重跑拿掉了。改成判它的反面，
    #   仍是同一件事的两面：编辑之后的实时那一帧不是"从该帧起跑"那一份（没有被重新播种），也不是导出那条
    #   从起点帧重放下来的世界。为什么不是弱化：原来那个等号与现在这个不等号判的都是"有没有按该帧重新播种"，
    #   而"编辑看得见"由上面 test_the_edit_is_visible_afterwards 守着；理由与 rewinds 由 test_351 的器械读数判。
    def test_an_edit_does_not_send_the_world_back_to_the_start_frame(self):
        self.assertNotEqual(self.rt["after_sha256"], self.here["after_sha256"],
                            "after the edit the real-time frame is the world of a session that starts at the "
                            "frame it stands on: the world was re-seeded on that frame")
        self.assertNotEqual(self.rt["after_sha256"], self.ex["after_sha256"],
                            "the real-time path produced the export path's bytes after the edit: the world was "
                            "sent back to the start frame and replayed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
