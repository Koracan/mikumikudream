#!/usr/bin/env python3
import os
import subprocess
import unittest

import tmp_root
#   读一页帮助**先问它成形了没有**（唯一实现住在 tests/api_json_support.py）：短了一截的读数在那一步
#   具名抛出，于是下面那些「清单里没有某个名字」说到的只可能是产品。
from api_json_support import operator_listing_text

MMDM = os.environ.get("MMDM_EXE") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "mmdm.exe")

EXE_SUFFIX = ".exe" if os.name == "nt" else ""


#: 两条"答案"缝（票 01 的注入臂）：判据点名给它们，其余一律剥掉 —— 继承来的一个都不许改变结论。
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
        self.assertIn("MikuMikuDream", out)
        self.assertIn("BT_BULLET_VERSION=276", out)
        self.assertIn("Bullet 2.76", out)

    def test_version_operator_matches_version_flag(self):
        flag = run_mmdm("--version")
        op = run_mmdm("version")
        self.assertEqual(op.returncode, 0, "stderr=%r" % op.stderr)
        bullet_flag = [l for l in flag.stdout.splitlines() if "BT_BULLET_VERSION" in l]
        bullet_op = [l for l in op.stdout.splitlines() if "BT_BULLET_VERSION" in l]
        self.assertTrue(bullet_flag and bullet_op)
        self.assertEqual(bullet_flag, bullet_op)


class HelpTest(unittest.TestCase):
    def test_help_exits_zero_and_lists_version(self):
        p = run_mmdm("--help")
        self.assertEqual(p.returncode, 0, "stderr=%r" % p.stderr)
        #   这一页先证明自己成形（唯一实现住在 tests/api_json_support.py）：短读在那一步具名抛出。
        listing = operator_listing_text(p)
        self.assertIn("usage", listing)
        self.assertIn("version", listing)
        self.assertIn("physics_selftest", listing)


class ArgumentErrorTest(unittest.TestCase):
    def test_unknown_operator_exits_nonzero(self):
        p = run_mmdm("no_such_operator")
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn("unknown operator", p.stderr + p.stdout)

    def test_unknown_parameter_exits_nonzero(self):
        p = run_mmdm("version", "--bogus", "1")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("no parameter --bogus", p.stderr + p.stdout)

    def test_unknown_global_option_exits_nonzero(self):
        p = run_mmdm("--definitely-not-an-option")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("unknown global option", p.stderr + p.stdout)


class PhysicsSelftestTest(unittest.TestCase):
    def test_selftest_is_green_and_reports_fixed_substeps(self):
        p = run_mmdm("physics_selftest")
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 0, out)
        self.assertNotIn("[FAIL]", out)
        self.assertIn("N=2", out)
        self.assertIn("steps=180", out)
        self.assertIn("dt=1/(30*2)", out)
        self.assertGreaterEqual(out.count("[OK]"), 5)
        self.assertIn("BT_BULLET_VERSION=276", out)
        self.assertIn("clamped to 1.0", out)
        self.assertIn("half height", out)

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
        self.assertIn("[WARN]", out)
        self.assertIn("unknown profile 'does-not-exist-yet'", out)
        self.assertIn("falling back to the builtin default", out)
        self.assertIn("steps=180", out)

    def test_builtin_profile_runs(self):
        p = run_mmdm("physics_selftest", "--profile", "builtin")
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 0, out)
        self.assertNotIn("[FAIL]", out)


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
        self.assertIn("ARGV ['hello', 'world']", p.stdout)

    def test_script_can_drive_an_operator_with_params(self):
        script = self.write_script("params_script.py", """\
import mmdm

result = mmdm.execute_operator("physics_selftest", substeps="4", profile="builtin")
assert result["ok"] is True, result
assert any("steps=360" in line for line in result["log"]), result["log"]
print("PARAMS_OK")
""")
        p = run_mmdm("-b", "--python", script)
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 0, out)
        self.assertIn("PARAMS_OK", p.stdout)

    def test_failing_assertion_exits_nonzero_with_traceback_on_stderr(self):
        script = self.write_script("bad_script.py", """\
assert 1 == 2, "deliberate failure"
""")
        p = run_mmdm("-b", "--python", script)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("Traceback", p.stderr)
        self.assertIn("deliberate failure", p.stderr)

    def test_unknown_operator_raises(self):
        script = self.write_script("unknown_op.py", """\
import mmdm

mmdm.execute_operator("no_such_operator")
""")
        p = run_mmdm("-b", "--python", script)
        self.assertNotEqual(p.returncode, 0)
        refusal_lines = [line for line in p.stderr.splitlines() if line.startswith("mmdm.")]
        self.assertEqual(
            refusal_lines, ["mmdm.UnknownOperatorError: [FAIL] unknown operator: no_such_operator"],
            "the Python side must raise the rejection type we named (not the generic KeyError) and the text must be the same as the CLI's: " + p.stderr)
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
        self.assertIn("no interactive entry", p.stderr)

    def test_missing_script_exits_nonzero(self):
        missing = os.path.join(self.tmp, "definitely-missing.py")
        p = run_mmdm("-b", "--python", missing)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("[FAIL]", p.stderr + p.stdout)

    def test_batch_requires_python_option(self):
        p = run_mmdm("-b")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--python", p.stderr + p.stdout)


# ==================== 一之二、一次判定否必须说得出理由，而且那句话必须送到 ====================


class TheAnswerSaysWhyAndArrivesTest(unittest.TestCase):
    """两条不变量，各配一条**只开窗口**的注入缝（缺省不存在，不设时逐字节不变）：

        **一次判定否的答案里必须有一行理由**；**rc=1 必须意味着那一行已经送到调用方手里**。

    为什么要有这一族（票 01 的现场）：一条判据读到 rc=1 而 stdout、stderr 都是零字符，就把
    "这一跑根本没有答案"读成了"产品判了否而什么都没说" —— 而这两件事在管子这一头逐格相同
    （子进程被收掉时内核给的也是 1）。产品这一侧于是必须自己把两件事各说一句：
    $MMDM_OPERATOR_SILENT_ANSWER=<算子名> 开出来的局面是"判定否而答案里一行为空"，
    $MMDM_OPERATOR_ANSWER_FAULT=drop|drop-late 开出来的是"答案送不出去"。
    """

    #: 一条**没有定义**的组合：这里只用它自己的理由行来判"答案里有没有理由"，
    #: 它为什么否由 test_16_selection 那一族判。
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
        #   正控：不设缝时答案是算子自己那一行理由，而"答案里没有理由"那句（registry 补的）不出现。
        proc = self.judged_no()
        self.assertEqual(proc.returncode, 1,
                         "a judged-no run no longer reports 1: rc=%r stdout=%r stderr=%r"
                         % (proc.returncode, proc.stdout[:200], proc.stderr[:200]))
        self.assertTrue(proc.stdout.strip(), "a judged-no run delivered no answer at all")
        self.assertIn("[FAIL]", proc.stdout, proc.stdout)
        self.assertNotIn("carries no line at all", proc.stdout,
                         "the registry replaced an answer that already had a line: " + proc.stdout)

    def test_a_judged_no_that_says_nothing_is_named_by_the_registry(self):
        #   反证：把那个算子答案里的行剔掉 ⇒ 答案里必须补一行点名这件事（一个什么都不说的否不是判定）。
        proc = self.judged_no({"MMDM_OPERATOR_SILENT_ANSWER": "gizmo_dump"})
        self.assertEqual(proc.returncode, 1,
                         "the silent answer is no longer a judged-no: rc=%r stderr=%r"
                         % (proc.returncode, proc.stderr[:300]))
        self.assertTrue(proc.stdout.strip(),
                        "a judged-no whose answer said nothing delivered nothing: the product is allowed"
                        " neither to stay silent nor to hide it")
        self.assertIn("judged no but its answer carries no line at all", proc.stdout)
        self.assertIn("gizmo_dump", proc.stdout,
                      "the line that names the silence does not name the operator: " + proc.stdout)

    def test_an_answer_that_cannot_be_written_is_a_named_refusal(self):
        #   反证（第一档）：一个字都送不出去 ⇒ 具名拒绝 rc=2，而不是"判 1 配零字节"。
        proc = run_mmdm("physics_selftest", "--substeps", "4",
                        env_extra={"MMDM_OPERATOR_ANSWER_FAULT": "drop"})
        self.assertEqual(proc.stdout, "", "a refusal wrote to stdout: %r" % proc.stdout[:200])
        self.assertEqual(proc.returncode, 2,
                         "an answer that never got out was not refused by name (rc=%r): %s"
                         % (proc.returncode, proc.stderr[:400]))
        self.assertIn("answer could not be written", proc.stderr)
        self.assertIn("nothing is undone", proc.stderr,
                      "the refusal does not say what became of the run it already did: " + proc.stderr)

    def test_an_answer_that_breaks_before_the_last_line_is_a_named_refusal(self):
        #   反证（第二档）：前几行到了、最后一行没到 ⇒ 同样具名拒绝，并点名是最后一行。
        proc = run_mmdm("physics_selftest", "--substeps", "4",
                        env_extra={"MMDM_OPERATOR_ANSWER_FAULT": "drop-late"})
        self.assertTrue(proc.stdout.strip(),
                        "the first lines did not get out although only the tail broke")
        self.assertEqual(proc.returncode, 2,
                         "a half-delivered answer was not refused (rc=%r): %s"
                         % (proc.returncode, proc.stderr[:400]))
        self.assertIn("last line could not be written", proc.stderr)
        self.assertIn("nothing is undone", proc.stderr)

    def test_the_healthy_answer_still_arrives_in_full(self):
        #   正控：不设缝时那条算子的答案照旧整段到达、判 0（这一对不许因为加固而变）。
        proc = run_mmdm("physics_selftest", "--substeps", "4")
        self.assertEqual(proc.returncode, 0, proc.stderr[:400])
        self.assertIn("[OK]", proc.stdout, proc.stdout[:400])
        self.assertEqual(proc.stderr, "", "a judged-yes answer wrote to stderr: " + proc.stderr[:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
