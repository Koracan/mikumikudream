#!/usr/bin/env python3
"""行数与键集合这一族（票 05 补判）：钉住文本行数的 15 条删了——机器读的是答案里的格子与闭集标记，行数不是；profile 文档的键集合改成只判已声明字段在场，产品加一个字段不再红。"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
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
if os.path.join(ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tools"))

import fixture_bytes  # noqa: E402  资产读写的唯一实现：判据只读夹具，改动只在副本上
from test_13_gui_shell import (gui_environment, launch_key, produces_product,  # noqa: E402
                                text_of, SAME_COMMAND)

import hashing  # noqa: E402
import tmp_root

from physics_invariants_support import (MODEL,
                                        MOTION,
                                        PROBE_FRAMES,
                                        PROBE_SUBSTEPS,
                                        TMP,
                                        cli_exe,
                                        run_gui,
                                        timeline_dump)








def probe_run(name, *argv):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = subprocess.run([cli_exe(), "physics_probe", "--synthetic", "chain-clean",
                           "--frames", str(PROBE_FRAMES), "--output", path, *argv],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data



PHYSICS_LINE = re.compile(
    r"^\[PHYSICS\] window op (?P<index>\d+) has_session=(?P<has_session>[01]) profile=(?P<profile>\S+) "
    r"origin=(?P<origin>\S+) substeps=(?P<substeps>\d+) step_seconds=(?P<step_seconds>\S+) "
    r"stepper=(?P<stepper>[01]) advanced=(?P<advanced>[01]) frame=(?P<frame>-?\d+) bones=(?P<bones>\d+) "
    r"world_sha256=(?P<world_sha256>\S+) bone_sha256=(?P<bone_sha256>\S+) "
    r"pose_sha256=(?P<pose_sha256>\S+) vertex_sha256=(?P<vertex_sha256>\S+)$")

ADVANCED_TEXT = "really advanced substep="

STATE_FRAME = 20
STATE_DIGESTS = ("world_sha256", "bone_sha256", "pose_sha256", "vertex_sha256")


def physics_lines(proc):
    out = []
    for line in proc.stdout.splitlines():
        match = PHYSICS_LINE.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            out.append(fields)
    return out


#   探针这一次跑的脚本：一行 = 一次算子调用（票 07：--script 只收文件，探针为每一次最外层调用印出
#   与 --op 同一套事实行）。"怎么写的"换了，"做了什么"一个字节都没动。
def probe_script(lines):
    os.makedirs(TMP, exist_ok=True)
    source = "import mmdm\n" + "".join(line + "\n" for line in lines)
    path = os.path.join(TMP, "probe-%s.py" % hashing.sha256_bytes(source.encode("utf-8"))[:16])
    if not os.path.isfile(path):
        scratch = path + ".%d.part" % os.getpid()
        with open(scratch, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(source)
        os.replace(scratch, path)
    return path


def load_the_fixtures():
    return ("mmdm.invoke_operator('open_model', path=%r)" % MODEL,
            "mmdm.invoke_operator('open_motion', path=%r)" % MOTION)


def frame_call(frame):
    return "mmdm.invoke_operator('set_frame', frame=%d)" % frame


HELP_ABOUT_CALL = "mmdm.invoke_operator('trigger_action', action='mmdm_action_help_about')"


class TheStateQueryIsReadOnlyTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_gui("python", "--profile", "stable", "--script", probe_script(
            load_the_fixtures() + (frame_call(STATE_FRAME), HELP_ABOUT_CALL, HELP_ABOUT_CALL,
                                   frame_call(STATE_FRAME))))
        cls.off_proc = run_gui("python", "--profile", "none", "--script", probe_script(
            load_the_fixtures() + (frame_call(STATE_FRAME), HELP_ABOUT_CALL)))

    def test_the_state_query_does_not_move_the_world_or_the_frame(self):
        blob = text_of(self.proc)
        self.assertEqual(self.proc.returncode, 0, blob)
        lines = physics_lines(self.proc)
        self.assertGreaterEqual(len(lines), 6, "the reading has to be there at all: %r" % (len(lines),))
        read = lines[2:]
        self.assertEqual([int(line["frame"]) for line in read], [STATE_FRAME] * len(read),
                         "the state query moved the frame number away: %r" % ([line["raw"] for line in read],))
        for field in STATE_DIGESTS:
            values = sorted({line[field] for line in read})
            self.assertEqual(len(values), 1,
                             "%s changed across the state query (the query moved the world): %r"
                             % (field, [line["raw"] for line in read]))
            self.assertNotEqual(values[0], "-", read[0]["raw"])

    def test_the_query_does_not_overwrite_the_frames_physics_conclusion(self):
        blob = text_of(self.proc)
        lines = physics_lines(self.proc)
        self.assertGreaterEqual(len(lines), 6, "the reading has to be there at all: %r" % (len(lines),))
        for line in lines[2:]:
            self.assertEqual(line["stepper"], "1", line["raw"])
            self.assertEqual(line["advanced"], "1",
                             "the state query washed away the conclusion that this frame really advanced a substep"
                             "（探针 [PHYSICS] 行）：%s\n%s" % (line["raw"], blob))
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
        self.assertGreaterEqual(len(lines), 4, "the reading has to be there at all: %r" % (len(lines),))
        for line in lines:
            self.assertEqual(line["stepper"], "0", line["raw"])
            self.assertEqual(line["advanced"], "0", line["raw"])



INPUT_CHANGE_MODES = ("none", "gravity", "substeps", "profile-identity")
INJECT_INDEX = 2
SEAM_FRAMES = 5
SEAM_SUBSTEPS = 2

SEAM_LINE = re.compile(
    r"^\[INFO\] input-change seam: mode=(?P<mode>\S+) frame=(?P<frame>-?\d+) "
    r"world_digest_before=(?P<before>0x[0-9a-f]{16}) world_digest_after=(?P<after>0x[0-9a-f]{16}) "
    r"world_rewound=(?P<rewound>[01])$")


def seam_probe(name, mode=None, frame=INJECT_INDEX, extra=()):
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
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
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
    return [list(frame["bodies"]) for frame in data["frames"]]



if __name__ == "__main__":
    unittest.main(verbosity=2)
