#!/usr/bin/env python3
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

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = os.path.join(ROOT, "build", "test-tmp", "fold-boundary")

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
        # setUpClass 拿到的也是这个函数（只是第一个参数是类）：抛 SkipTest 才在两种调用点都成立。
        raise unittest.SkipTest(
            "the build product is not on this machine: %s (looked for: %s; first run "
            "`mise run build`; or point the MMDM_EXE environment variable at an mmdm.exe somewhere else)"
            % (", ".join(missing), "; ".join(paths)))


def run_mmdm(*argv, timeout=900):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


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

    def test_a_live_model_ik_whose_joint_is_outside_the_chain_is_refused_by_name(self):
        proc, output = self.collapse_case("leg-narrow-refused", self.narrow)
        text = text_of(proc)
        self.assertNotEqual(proc.returncode, 0,
                            "the narrow chain was taken for reproducible -- the premise check did not fire?\n"
                            + text)
        self.assertIn("collapse.fold_boundary:", text)
        self.assertIn(IK_NAME, text, "the refusal must name that IK bone")
        self.assertIn("'" + KNEE_NAME + "' (index %d)" % KNEE, text,
                      "the refusal must name **which bone outside the chain** it turned to (not just a count)")
        self.assertIn("WHY:", text, "the refusal must say why the fold cannot reproduce the source pose")
        self.assertIn("WHAT TO DO:", text, "the refusal must give the user at least one actionable way forward")
        self.assertIn("rotates outside the chain", text)
        self.assertFalse(os.path.isfile(output), "a refusal must not leave a product behind (the write-to-disk discipline)")
        print("[INFO] fixture narrow-chain refusal (excerpt): %s" % text.strip().splitlines()[-1][:600])

    def test_the_refusal_is_not_the_self_check_numbers(self):
        proc, _ = self.collapse_case("leg-narrow-not-numbers", self.narrow)
        text = text_of(proc)
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("collapse.selfcheck_failed", text,
                         "it fell back to the 'numbers only' refusal -- the premise check it names did not fire\n"
                         + text[-3000:])
        self.assertNotIn("collapse.selfcheck:", text,
                         "the premise check has to happen **before** the self check (a refusal must not run "
                         "as far as the self check step)\n" + text[-3000:])
        self.assertIn("collapse.fold_boundary:", text)

    def test_an_ik_that_the_source_never_switches_on_does_not_trigger_the_condition(self):
        proc, output = self.collapse_case("leg-narrow-ikoff", self.narrow_off, motion=IK_OFF_MOTION)
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0,
                         "an IK that is off for the whole run must not trigger the premise refusal:\n"
                         + text[-4000:])
        self.assertIn("collapse.fold_boundary.skip:", text, "an exemption must be **said out loud** (never silent)")
        self.assertIn(IK_NAME, text, "the exemption must name which IK was never turned on")
        self.assertTrue(os.path.isfile(output), "a green run must leave a product behind")
        position, rotation = assert_below_tolerance(self, proc, "IK off for the whole run")
        print("[INFO] fixture narrow chain + IK off throughout: "
              "rc=0 max_position_error=%s max_rotation_error=%s"
              % (position, rotation))

    def test_the_condition_does_not_fire_when_nothing_is_taken_over(self):
        proc, output = self.collapse_case("leg-clean", self.clean)
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0,
                         "with nothing taken over the premise refusal must not trigger:\n" + text[-4000:])
        self.assertNotIn("collapse.fold_boundary", text)
        self.assertIn("collapse.takeover: frames=0", text)
        self.assertEqual(read_bytes(output), read_bytes(LEG_MOTION),
                         "collapsing right after the transform must copy the source motion back byte for byte (ADR-0011)")

    def test_the_condition_passes_when_every_driven_joint_is_a_chain_link(self):
        proc, output = self.collapse_case("leg-good", self.good)
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0,
                         "when every driven joint is a chain link it must not be refused:\n" + text[-4000:])
        self.assertNotIn("collapse.fold_boundary", text)
        self.assertTrue(os.path.isfile(output))
        position, rotation = assert_below_tolerance(self, proc, "good chain")
        print("[INFO] fixture good chain: rc=0 max_position_error=%s max_rotation_error=%s"
              % (position, rotation))

    def test_the_self_check_tolerance_is_unchanged(self):
        proc, _ = self.collapse_case("leg-good-tolerance", self.good)
        self.assertEqual(proc.returncode, 0)
        self.assertIn(TOLERANCE_TEXT, text_of(proc),
                      "the self-check tolerance was changed -- this ticket does not allow that "
                      "(change the ticket first)\n" + text_of(proc)[-2000:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
