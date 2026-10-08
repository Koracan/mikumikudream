#!/usr/bin/env python3
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import ground_truth as gt  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = tmp_root.tmp_dir("t40-ik-takeover")

EXPECTED_CHECKS = 45

ON_FRAME = 20
OFF_FRAME = 12
IK_BONE = "左足ＩＫ"


def sha256(path):
    with open(path, "rb") as handle:
        return hashing.sha256_bytes(handle.read())


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def run_mmdm(*argv, timeout=900):
    return subprocess.run([MMDM, *argv], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


class IkTakeoverInvokeTest(unittest.TestCase):
    def assert_both_entries_agree(self, label, model, motion):
        out_dir = os.path.join(WORK, label)
        shutil.rmtree(out_dir, ignore_errors=True)
        os.makedirs(out_dir, exist_ok=True)
        cli_pre = os.path.join(out_dir, "cli-pre.ikgraph")
        cli_marked = os.path.join(out_dir, "cli-marked.ikgraph")
        pre = os.path.join(out_dir, "probe-pre.ikgraph")
        invoke = os.path.join(out_dir, "probe-invoke.ikgraph")
        execute = os.path.join(out_dir, "probe-execute.ikgraph")

        derive = run_mmdm("ik_graph_from_model", "--model", model, "--bindings", cli_pre)
        self.assertEqual(derive.returncode, 0, "%s: ik_graph_from_model failed: %s%s" % (label, derive.stdout, derive.stderr))
        self.assertIn("takeover.count=0", open(cli_pre, encoding="utf-8").read(),
                      "%s: a freshly derived graph must not carry any takeover frame" % label)

        shutil.copyfile(cli_pre, cli_marked)
        mark = run_mmdm("ik_takeover", "--model", model, "--bindings", cli_marked, "--frame", str(ON_FRAME))
        self.assertEqual(mark.returncode, 0, "%s: CLI ik_takeover failed: %s%s" % (label, mark.stdout, mark.stderr))
        cli_text = open(cli_marked, encoding="utf-8").read()
        self.assertIn("takeover.count=1", cli_text, "%s: the CLI graph has no takeover frame" % label)
        self.assertIn("takeover.0.frame=%d" % ON_FRAME, cli_text, "%s: the CLI marks a different frame than %d" % (label, ON_FRAME))

        proc = run_mmdm("ik_takeover_probe", "--model", model, "--motion", motion, "--chain", IK_BONE,
                        "--frame", str(ON_FRAME), "--off_frame", str(OFF_FRAME),
                        "--pre_graph", pre, "--invoke_graph", invoke, "--execute_graph", execute)
        text = proc.stdout + proc.stderr
        print(text, end="")
        self.assertEqual(proc.returncode, 0, "%s: the self-check operator went red: %s" % (label, text))
        self.assertIn("%d/%d checks passed" % (EXPECTED_CHECKS, EXPECTED_CHECKS), text,
                      "%s: not all %d checks passed (dropping a check must go red too)" % (label, EXPECTED_CHECKS))

        for name, left, right in (("derived graph (probe vs CLI)", pre, cli_pre),
                                  ("graph after takeover (invoke vs CLI)", invoke, cli_marked),
                                  ("graphs from both entries (invoke vs execute)", invoke, execute)):
            left_bytes, right_bytes = read_bytes(left), read_bytes(right)
            self.assertTrue(left_bytes, "%s: %s is empty" % (label, left))
            self.assertEqual(len(left_bytes), len(right_bytes),
                             "%s: %s differs in byte count (%d vs %d)" % (label, name, len(left_bytes), len(right_bytes)))
            self.assertEqual(hashing.sha256_bytes(left_bytes), hashing.sha256_bytes(right_bytes),
                             "%s: %s has a different sha256" % (label, name))
            self.assertEqual(left_bytes, right_bytes, "%s: %s is not byte-for-byte identical" % (label, name))

    def test_fixture_single_leg_ik(self):
        self.assert_both_entries_agree("single-leg-ik", os.path.join(FIXTURES, "single-leg-ik.pmx"),
                                       os.path.join(FIXTURES, "single-leg-ik.vmd"))

    def test_full_character_model_miku_ten_chains(self):
        miku = gt.require_miku()
        self.assert_both_entries_agree("miku", miku, os.path.join(FIXTURES, "single-leg-ik.vmd"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
