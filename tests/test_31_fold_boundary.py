#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是5 条整条用例（只判一句拼法或标题）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。"""
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ground_truth as gt  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = tmp_root.tmp_dir("fold-boundary")

LEG_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
IK_OFF_MOTION = os.path.join(FIXTURES, "ik-toggle-off-nocam.vmd")

HIP, KNEE, ANKLE, TOE, IK_BONE = 1, 2, 3, 4, 5
HIP_NAME, KNEE_NAME, ANKLE_NAME, TOE_NAME, IK_NAME = "左足", "左ひざ", "左足首", "左つま先", "左足ＩＫ"


TOLERANCE = 1.0e-4
TOLERANCE_TEXT = "tolerance 9.99999975e-05 / 9.99999975e-05"
SELFCHECK_RE = re.compile(r"collapse\.selfcheck: frames=(\d+) samples=(\d+) max_position_error=(\S+) "
                          r"max_rotation_error=(\S+)")
DRAGS_RE = re.compile(r"drags \[([^\]]*)\]")


def require_binaries(_case, *paths):
    missing = [p for p in paths if not os.path.isfile(p)]
    if missing:
        # 这个函数在 setUpClass 与实例两处都被调，只有抛 SkipTest 两处都成立
        raise unittest.SkipTest(
            "the build product is not on this machine: %s (looked for: %s; first run "
            "`mise run build`; or point the MMDM_EXE environment variable at an mmdm.exe somewhere else)"
            % (", ".join(missing), "; ".join(paths)))


def run_mmdm(*argv):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def convert(model, motion, chain, end, bindings):
    return run_mmdm("fk_to_ik", "--model", model, "--motion", motion, "--chain", chain, "--end", end,
                    "--bindings", bindings)


def take_over(model, motion, bindings):
    return run_mmdm("ik_takeover", "--model", model, "--motion", motion, "--bindings", bindings,
                    "--frames", "all")


def collapse(model, motion, output, bindings):
    return run_mmdm("collapse", "--model", model, "--motion", motion, "--output", output,
                    "--bindings", bindings)


def text_of(proc):
    return proc.stdout + proc.stderr


def selfcheck_errors(proc):
    match = SELFCHECK_RE.search(text_of(proc))
    if match is None:
        raise AssertionError("no collapse.selfcheck line:\n" + text_of(proc)[-4000:])
    return float(match.group(3)), float(match.group(4))


def assert_below_tolerance(case, proc, what):
    position, rotation = selfcheck_errors(proc)
    case.assertLessEqual(position, TOLERANCE,
                          "%s: position error %s is over the self-check threshold\n%s"
                          % (what, position, text_of(proc)))
    case.assertLessEqual(rotation, TOLERANCE,
                          "%s: rotation error %s is over the self-check threshold\n%s"
                          % (what, rotation, text_of(proc)))
    return position, rotation


def build_graph(tag, model, motion, chain, end, taken_over=True):
    os.makedirs(WORK, exist_ok=True)
    graph = os.path.join(WORK, tag + ".ikgraph")
    if os.path.exists(graph):
        os.remove(graph)
    first = convert(model, motion, chain, end, graph)
    second = None
    if taken_over:
        second = take_over(model, motion, graph)
    return graph, (first, second)


class FixtureBoundaryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        require_binaries(cls, MMDM)
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)
        cls.narrow, (cls.narrow_fk, cls.narrow_mark) = build_graph("leg-narrow", LEG_MODEL, LEG_MOTION,
                                                                   "hip", "ankle")
        cls.narrow_off, (cls.narrow_off_fk, cls.narrow_off_mark) = build_graph(
            "leg-narrow-ikoff", LEG_MODEL, IK_OFF_MOTION, "hip", "ankle")
        cls.good, (cls.good_fk, cls.good_mark) = build_graph("leg-good", LEG_MODEL, LEG_MOTION,
                                                             "hip,knee", "ankle")
        cls.clean, (cls.clean_fk, _) = build_graph("leg-clean", LEG_MODEL, LEG_MOTION, "hip", "ankle",
                                                   taken_over=False)
        for name, procs in (("narrow", (cls.narrow_fk, cls.narrow_mark)),
                            ("narrow-ikoff", (cls.narrow_off_fk, cls.narrow_off_mark)),
                            ("good", (cls.good_fk, cls.good_mark)),
                            ("clean", (cls.clean_fk,))):
            for index, proc in enumerate(procs):
                if proc is None:
                    continue
                if proc.returncode != 0:
                    raise AssertionError("%s step %d (building the graph) is already red, so every case "
                                         "after it is meaningless:\n%s"
                                         % (name, index, text_of(proc)))

    def collapse_case(self, tag, graph, motion=LEG_MOTION):
        output = os.path.join(WORK, tag + ".vmd")
        if os.path.exists(output):
            os.remove(output)
        return collapse(LEG_MODEL, motion, output, graph), output

    def test_the_self_check_tolerance_is_unchanged(self):
        proc, _ = self.collapse_case("leg-good-tolerance", self.good)
        self.assertEqual(proc.returncode, 0)
        self.assertIn(TOLERANCE_TEXT, text_of(proc),
                      "the self-check tolerance was changed -- this ticket does not allow that "
                      "(change the ticket first)\n" + text_of(proc)[-2000:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
