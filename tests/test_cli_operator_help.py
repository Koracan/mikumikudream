#!/usr/bin/env python3
import os
import re
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "cli-operator-help")

BAKE_START_HELP = ("the START FRAME (default 0, ADR-0009): the physics world is REBUILT here from THIS frame's "
                   "animated pose with zero velocities, and physics is NOT advanced within the start frame -- "
                   "that frame's output is bit-equal to its FK pose, so the physics starts on the next frame. "
                   "This means 'start simulating here', NOT 'clip out a range' -- to clip, bake/evaluate 0..end "
                   "and cut afterwards. The start frame is recorded in manifest.json physics.start_frame")
DUMP_BONES_START_HELP = ("first frame to simulate from (default 0); the physics world is REBUILT at this frame "
                         "(velocities start from zero), so this means 'start simulating here', NOT 'clip out a range' "
                         "-- to clip, bake/evaluate 0..end and cut afterwards")


def run_mmdm(*argv, cwd=None, timeout=300):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd or ROOT)


def global_help_blocks(stdout):
    blocks, current, inside = {}, None, False
    for line in stdout.splitlines():
        if line == "operators:":
            inside = True
            continue
        if not inside:
            continue
        if line.startswith("  ") and not line.startswith("    ") and line.strip():
            current = line.strip().split()[0]
            blocks[current] = []
        elif current is not None:
            blocks[current].append(line)
    return {name: "\n".join(body) for name, body in blocks.items()}


class OperatorHelpTest(unittest.TestCase):
    def test_global_help_renders_names_types_requiredness_and_help_text(self):
        proc = run_mmdm("--help")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        out = proc.stdout
        self.assertIn("usage", out)
        self.assertIn("--start <value>", out)
        self.assertIn("--model <value>", out)
        self.assertRegex(out, r"--model <value>\s+required")
        self.assertRegex(out, r"--start <value>\s+optional")
        self.assertIn(BAKE_START_HELP, out)
        self.assertIn(DUMP_BONES_START_HELP, out)

    def test_every_operator_block_carries_a_params_section(self):
        proc = run_mmdm("--help")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        blocks = global_help_blocks(proc.stdout)
        self.assertIn("bake", blocks)
        self.assertIn("dump_bones", blocks)
        self.assertIn("report", blocks)
        self.assertGreaterEqual(len(blocks), 10, sorted(blocks))
        for name, body in blocks.items():
            self.assertIn("params:", body, "%s 的块里没有 params: 小节" % name)
            if "(none)" in body:
                continue
            param_lines = [line for line in body.splitlines()
                           if re.match(r"^\s+--\S+\s+(<value>|\(flag\))\s+(required|optional)\b", line)]
            self.assertTrue(param_lines, "%s 一个参数行都没渲染出来" % name)
            for line in param_lines:
                tail = re.split(r"\s+(?:required|optional)\s+", line, maxsplit=1)[-1].strip()
                self.assertNotEqual(tail, line.strip(), "参数行没有 required/optional 列: %r" % line)

    def test_per_operator_help_shows_the_same_text_three_ways(self):
        for argv in (("--help", "bake"), ("bake", "--help"), ("help", "bake")):
            proc = run_mmdm(*argv)
            self.assertEqual(proc.returncode, 0, "%r -> %s%s" % (argv, proc.stdout, proc.stderr))
            self.assertIn("bake:", proc.stdout)
            self.assertIn("usage:", proc.stdout)
            self.assertIn("params:", proc.stdout)
            self.assertRegex(proc.stdout, r"--model <value>\s+required")
            self.assertIn(BAKE_START_HELP, proc.stdout)
            self.assertIn("NOT advanced within the start frame", proc.stdout)
            self.assertIn("manifest.json physics.start_frame", proc.stdout)

    def test_dump_bones_help_carries_its_own_start_wording(self):
        proc = run_mmdm("dump_bones", "--help")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn(DUMP_BONES_START_HELP, proc.stdout)
        self.assertRegex(proc.stdout, r"--output <value>\s+required")

    def test_unknown_operator_for_help_is_an_error_not_a_silent_success(self):
        proc = run_mmdm("--help", "no_such_operator")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("unknown operator", proc.stdout + proc.stderr)

    def test_help_never_executes_an_operator(self):
        work = os.path.join(TMP, "empty-cwd")
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        for argv in (("--help",), ("--help", "bake"), ("bake", "--help")):
            proc = run_mmdm(*argv, cwd=work)
            self.assertEqual(proc.returncode, 0, "%r -> %s%s" % (argv, proc.stdout, proc.stderr))
            self.assertNotIn("[OK]", proc.stdout)
            self.assertNotIn("wrote", proc.stdout)
            self.assertEqual(os.listdir(work), [], "%r 在空目录里产生了文件" % (argv,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
