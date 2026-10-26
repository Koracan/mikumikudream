#!/usr/bin/env python3
"""票 17：删了「全角色模型十根链」那一条。它判的是同一件事实（45 条自检全过、三条路径的图逐字节相同）在第二个模型上的重演，代价是真资产 miku；重新立的条件：十链模型在 takeover 这条路上会走出与夹具不同的分支（那时两条不再是同一件事实）。

票 02 改判：接管账没有了。「这一帧由 IK 驱动」= 这一帧有没有那个控制器的键，所以这一段判的是
两件事：一条抓取写的是控制器的键（不是图里的一个标记），以及窗口那一条入口与命令行那一条入口
写出来的动作逐字节相同。图在两条入口上都不再被写（前后逐字节相同），这一条仍判。
"""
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

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = tmp_root.tmp_dir("t40-ik-takeover")

EXPECTED_CHECKS = 37

ON_FRAME = 20
OFF_FRAME = 12
IK_BONE = "左足ＩＫ"


def sha256(path):
    with open(path, "rb") as handle:
        return hashing.sha256_bytes(handle.read())


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def run_mmdm(*argv):
    return subprocess.run([MMDM, *argv], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


class IkTakeoverInvokeTest(unittest.TestCase):
    def assert_both_entries_agree(self, label, model, motion):
        out_dir = os.path.join(WORK, label)
        shutil.rmtree(out_dir, ignore_errors=True)
        os.makedirs(out_dir, exist_ok=True)
        cli_pre = os.path.join(out_dir, "cli-pre.ikgraph")
        cli_marked = os.path.join(out_dir, "cli-marked.ikgraph")
        pre = os.path.join(out_dir, "probe-pre.ikgraph")
        invoke = os.path.join(out_dir, "probe-invoke.vmd")
        execute = os.path.join(out_dir, "probe-execute.vmd")

        derive = run_mmdm("ik_graph_from_model", "--model", model, "--bindings", cli_pre)
        self.assertEqual(derive.returncode, 0, "%s: ik_graph_from_model failed: %s%s" % (label, derive.stdout, derive.stderr))
        self.assertIn("constraint.0.source=model", open(cli_pre, encoding="utf-8").read(),
                      "%s: a derived graph must say every constraint comes from the model" % label)
        self.assertNotIn("takeover", open(cli_pre, encoding="utf-8").read(),
                         "%s: the graph still carries a takeover account (did the format go back?)" % label)

        #   命令行那一条入口：图的字节前后必须相同，写下来的是动作里那个控制器的键。
        before = sha256(cli_pre)
        shutil.copyfile(cli_pre, cli_marked)
        mark = run_mmdm("ik_takeover", "--model", model, "--bindings", cli_marked, "--motion", motion,
                        "--frame", str(ON_FRAME), "--output", os.path.join(out_dir, "cli-marked.vmd"))
        self.assertEqual(mark.returncode, 0, "%s: CLI ik_takeover failed: %s%s" % (label, mark.stdout, mark.stderr))
        self.assertEqual(sha256(cli_marked), before, "%s: the CLI entry changed the constraint graph" % label)
        self.assertTrue(os.path.isfile(os.path.join(out_dir, "cli-marked.vmd")),
                        "%s: the CLI entry wrote no motion although the frame carried no controller key" % label)

        proc = run_mmdm("ik_takeover_probe", "--model", model, "--motion", motion, "--chain", IK_BONE,
                        "--frame", str(ON_FRAME), "--off_frame", str(OFF_FRAME),
                        "--pre_graph", pre, "--invoke_motion", invoke, "--execute_motion", execute)
        text = proc.stdout + proc.stderr
        print(text, end="")
        self.assertEqual(proc.returncode, 0, "%s: the self-check operator went red: %s" % (label, text))
        self.assertIn("%d/%d checks passed" % (EXPECTED_CHECKS, EXPECTED_CHECKS), text,
                      "%s: not all %d checks passed (dropping a check must go red too)" % (label, EXPECTED_CHECKS))

        for name, left, right in (("derived graph (probe vs CLI)", pre, cli_pre),
                                  ("motion the grab wrote (invoke vs CLI)", invoke, os.path.join(out_dir, "cli-marked.vmd")),
                                  ("motions from both entries (invoke vs execute)", invoke, execute)):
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
