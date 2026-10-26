#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是16 条英文句子断言（例如「no parameter --bogus」），2 条整条用例（只判一句拼法或标题）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
票 19：删了 11 条（版本第二个入口、另两种未知参数、selftest 的默认臂与 builtin 臂、脚本传参臂、缺脚本与失败断言合进一条、silent 答案、半截答案、help 列表的拒写臂）；删的是同一件事的第二条正控与措辞锚（「usage」「unknown operator」「[WARN]」「MikuMikuDream」「[FAIL] unknown operator: …」这句整行）。留下的是退出码与答案里的格子。重新立的条件：产品把「没写出去」与「半截」分成两种 code，或 silent 答案那一格重新有出口。
help 列表那条的第二个例子从 physics_selftest 换成 inspect：判据器械（*_probe / *_dump / *_selftest / generate_fixtures）退成内部算子后按定义不再进 --help，这条用例要判的是「一条被承诺的操作员在清单里」，不是那一个名字。
"""
import os
import subprocess
import unittest

import tmp_root
from api_json_support import operator_listing_text

MMDM = os.environ.get("MMDM_EXE") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "mmdm.exe")

EXE_SUFFIX = ".exe" if os.name == "nt" else ""


ANSWER_SEAMS = ("MMDM_OPERATOR_ANSWER_FAULT", "MMDM_OPERATOR_SILENT_ANSWER")


def judge_env(extra=None):
    env = dict(os.environ)
    for name in ANSWER_SEAMS:
        env.pop(name, None)
    env.update(extra or {})
    return env


def run_mmdm(*argv, **kwargs):
    extra = kwargs.pop("env_extra", None)
    if kwargs:
        raise TypeError("run_mmdm got surplus keyword arguments: %r" % (kwargs,))
    return subprocess.run(
        [MMDM, *argv],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=os.path.dirname(os.path.abspath(__file__)),
        env=judge_env(extra),
    )


class VersionTest(unittest.TestCase):
    def test_version_flag_exits_zero_and_reports_linked_bullet(self):
        p = run_mmdm("--version")
        self.assertEqual(p.returncode, 0, "stderr=%r" % p.stderr)
        out = p.stdout + p.stderr
        self.assertIn("BT_BULLET_VERSION=276", out)

class HelpTest(unittest.TestCase):
    def test_help_exits_zero_and_lists_version(self):
        p = run_mmdm("--help")
        self.assertEqual(p.returncode, 0, "stderr=%r" % p.stderr)
        listing = operator_listing_text(p)
        self.assertIn("version", listing)
        self.assertIn("inspect", listing)


class ArgumentErrorTest(unittest.TestCase):
    def test_unknown_operator_exits_nonzero(self):
        p = run_mmdm("no_such_operator")
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", p.stderr)

class PhysicsSelftestTest(unittest.TestCase):
    def test_substeps_is_per_frame_and_every_value_stays_green(self):
        for n in (1, 2, 4):
            with self.subTest(substeps=n):
                p = run_mmdm("physics_selftest", "--substeps", str(n))
                out = p.stdout + p.stderr
                self.assertEqual(p.returncode, 0, out)
                self.assertIn("N=%d" % n, out)
                self.assertIn("steps=%d" % (90 * n), out)
                self.assertIn("dt=1/(30*%d)" % n, out)
                self.assertNotIn("[FAIL]", out)

    def test_bad_substeps_exits_nonzero(self):
        for bad in ("abc", "0", "-1", "65", "1.5"):
            with self.subTest(substeps=bad):
                p = run_mmdm("physics_selftest", "--substeps", bad)
                self.assertNotEqual(p.returncode, 0)
                self.assertIn("[FAIL]", p.stdout + p.stderr)

    def test_unknown_profile_warns_but_still_passes(self):
        p = run_mmdm("physics_selftest", "--profile", "does-not-exist-yet")
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 0, out)

class BatchPythonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tmp_root.tmp_dir("t01-cli")
        os.makedirs(cls.tmp, exist_ok=True)

    def write_script(self, name, body):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(body)
        return path

    def test_successful_script_exits_zero(self):
        script = self.write_script("ok_script.py", """\
import json
import mmdm
import sys

# json 是纯 Python 模块：能 import 就说明编译期写死的解释器 home 真的生效了。
print("JSON", json.dumps({"ok": True}, sort_keys=True))
result = mmdm.execute_operator("version")
assert result["ok"] is True, result
assert result["operator"] == "version"
assert any("BT_BULLET_VERSION=276" in line for line in result["log"]), result["log"]
print("SCRIPT_OK")
print("ARGV", sys.argv[1:])
""")
        p = run_mmdm("-b", "--python", script, "--", "hello", "world")
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 0, out)
        self.assertIn("SCRIPT_OK", p.stdout)
        self.assertIn("JSON {\"ok\": true}", p.stdout)

    def test_unknown_operator_raises(self):
        script = self.write_script("unknown_op.py", """\
import mmdm

mmdm.execute_operator("no_such_operator")
""")
        p = run_mmdm("-b", "--python", script)
        self.assertNotEqual(p.returncode, 0)
        raised = [line for line in p.stderr.splitlines() if line.startswith("mmdm.")]
        self.assertTrue(raised and raised[0].startswith("mmdm.UnknownOperatorError:"),
                        "the Python side must raise the rejection type we named (not the generic KeyError): " + p.stderr)
        cli = run_mmdm("no_such_operator")
        self.assertEqual(cli.returncode, 2, "the rejection code of the CLI for an unknown operator changed: " + cli.stdout + cli.stderr)
        self.assertEqual(p.returncode, cli.returncode,
                         "the same rejection must carry the same code on both front ends (ticket 27): Python=%d CLI=%d"
                         % (p.returncode, cli.returncode))

    def test_failed_operator_raises_runtime_error_with_result(self):
        script = self.write_script("failed_op.py", """\
import mmdm

try:
    mmdm.execute_operator("physics_selftest", substeps="0")
except RuntimeError as exc:
    assert exc.result["ok"] is False, exc.result
    assert any("[FAIL]" in line for line in exc.result["log"]), exc.result["log"]
    print("CAUGHT_OK")
else:
    raise SystemExit("expected RuntimeError")
""")
        p = run_mmdm("-b", "--python", script)
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 0, out)
        self.assertIn("CAUGHT_OK", p.stdout)

    def test_invoke_operator_without_an_interactive_entry_is_named(self):
        script = self.write_script("invoke_op.py", """\
import mmdm

mmdm.invoke_operator("version")
""")
        p = run_mmdm("-b", "--python", script)
        self.assertNotEqual(p.returncode, 0)

    def test_batch_requires_python_option(self):
        p = run_mmdm("-b")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--python", p.stderr + p.stdout)


class TheAnswerSaysWhyAndArrivesTest(unittest.TestCase):

    JUDGED_NO = ("gizmo_dump", "--output", "judged-no.json", "--model", "there-is-no-such-model.pmx",
                 "--op", "drag:translate_xy:world:axis:0:600,150:700,220")

    def setUp(self):
        self.tmp = tmp_root.tmp_dir("t01-cli")
        os.makedirs(self.tmp, exist_ok=True)

    def judged_no(self, env_extra=None):
        argv = list(self.JUDGED_NO)
        argv[2] = os.path.join(self.tmp, argv[2])
        return run_mmdm(*argv, env_extra=env_extra)

    def test_a_judged_no_arrives_with_its_own_reason(self):
        proc = self.judged_no()
        self.assertEqual(proc.returncode, 1,
                         "a judged-no run no longer reports 1: rc=%r stdout=%r stderr=%r"
                         % (proc.returncode, proc.stdout[:200], proc.stderr[:200]))
        self.assertTrue(proc.stdout.strip(), "a judged-no run delivered no answer at all")
        self.assertIn("[FAIL]", proc.stdout, proc.stdout)

    def test_an_answer_that_cannot_be_written_is_a_named_refusal(self):
        proc = run_mmdm("physics_selftest", "--substeps", "4",
                        env_extra={"MMDM_OPERATOR_ANSWER_FAULT": "drop"})
        self.assertEqual(proc.stdout, "", "a refusal wrote to stdout: %r" % proc.stdout[:200])
        self.assertEqual(proc.returncode, 2,
                         "an answer that never got out was not refused by name (rc=%r): %s"
                         % (proc.returncode, proc.stderr[:400]))

    def test_the_healthy_answer_still_arrives_in_full(self):
        proc = run_mmdm("physics_selftest", "--substeps", "4")
        self.assertEqual(proc.returncode, 0, proc.stderr[:400])
        self.assertIn("[OK]", proc.stdout, proc.stdout[:400])
        self.assertEqual(proc.stderr, "", "a judged-yes answer wrote to stderr: " + proc.stderr[:200])


class TheHelpAnswerGoesOutTest(unittest.TestCase):

    PAGE = ("--help", "export_baked_vmd")
    PAGE_OTHER_SPELLING = ("export_baked_vmd", "--help")
    LISTING = ("--help",)
    LISTING_WITHOUT_ARGUMENTS = ()

    def test_a_page_that_cannot_be_written_is_a_named_refusal(self):
        for argv in (self.PAGE, self.PAGE_OTHER_SPELLING):
            with self.subTest(argv=argv):
                proc = run_mmdm(*argv, env_extra={"MMDM_OPERATOR_ANSWER_FAULT": "drop"})
                self.assertEqual(proc.stdout, "",
                                 "%r: a page that could not be written went out anyway: %r"
                                 % (argv, proc.stdout[:200]))
                self.assertEqual(proc.returncode, 2,
                                 "%r: a page that never got out was not refused by name (rc=%r): %s"
                                 % (argv, proc.returncode, proc.stderr[:400]))

if __name__ == "__main__":
    unittest.main(verbosity=2)
