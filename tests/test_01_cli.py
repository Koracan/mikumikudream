#!/usr/bin/env python3
"""票 01 的 CLI 缝测试：只通过 subprocess 跑 mmdm，断言退出码与 stdout/stderr（plan §7）。

被构建的 mmdm 路径从环境变量 MMDM_EXE 拿（tests/run_all.py 设置）。
"""
import os
import subprocess
import unittest

MMDM = os.environ.get("MMDM_EXE") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "mmdm.exe")

EXE_SUFFIX = ".exe" if os.name == "nt" else ""


def run_mmdm(*argv, timeout=300):
    """跑一次 mmdm，返回 CompletedProcess（stdout/stderr 已解码）。"""
    return subprocess.run(
        [MMDM, *argv],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        cwd=os.path.dirname(os.path.abspath(__file__)),
    )


class VersionTest(unittest.TestCase):
    def test_version_flag_exits_zero_and_reports_linked_bullet(self):
        p = run_mmdm("--version")
        self.assertEqual(p.returncode, 0, "stderr=%r" % p.stderr)
        out = p.stdout + p.stderr
        self.assertIn("MikuMikuDream", out)
        # 必须能看出链接进来的是 Bullet 2.76（issue 01 验收项）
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
        self.assertIn("usage", p.stdout)
        self.assertIn("version", p.stdout)
        self.assertIn("physics_selftest", p.stdout)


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
    """physics_selftest：MMD 重力约定下的单刚体下落 + 阻尼夹取（plan §5、issue 01 验收项）。"""

    def test_selftest_is_green_and_reports_fixed_substeps(self):
        p = run_mmdm("physics_selftest")
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 0, out)
        self.assertNotIn("[FAIL]", out)
        # 子步数 N 与总步数必须写出来（plan §6：N 进报告）
        self.assertIn("N=2", out)
        self.assertIn("steps=180", out)
        self.assertIn("dt=1/(30*2)", out)
        # 五条以上断言全绿
        self.assertGreaterEqual(out.count("[OK]"), 5)
        # 链接进来的必须是 2.76，且越界阻尼被夹取
        self.assertIn("BT_BULLET_VERSION=276", out)
        self.assertIn("clamped to 1.0", out)
        self.assertIn("half height", out)

    def test_substeps_is_per_frame_and_every_value_stays_green(self):
        # --substeps N = 每帧子步数：dt = 1/(30*N)，模拟时长固定 90 帧，总步数 = 90*N。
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
        # 具名 profile 是票 05 的产物；本票要给 WARN 但正常跑完。
        p = run_mmdm("physics_selftest", "--profile", "does-not-exist-yet")
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 0, out)
        self.assertIn("[WARN]", out)
        # 必须说清是「未知 profile → 回退内置默认」，票 05 会换成真的 profile 文件
        self.assertIn("unknown profile 'does-not-exist-yet'", out)
        self.assertIn("falling back to the builtin default", out)
        self.assertIn("steps=180", out)

    def test_builtin_profile_runs(self):
        p = run_mmdm("physics_selftest", "--profile", "builtin")
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 0, out)
        self.assertNotIn("[FAIL]", out)


class BatchPythonTest(unittest.TestCase):
    """mmdm -b --python script.py：嵌入 CPython 驱动算子（plan §6、issue 01 验收项）。

    脚本写在 build/test-tmp/ 下：不依赖 %TEMP%（运行期环境为空），也不会污染仓库。
    """

    @classmethod
    def setUpClass(cls):
        cls.tmp = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp")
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
        # 票 27（tech lead 裁决）：老的 pin 是「stderr 里有 "KeyError" 子串」—— 那等于让 Python 的
        # **基类名**决定我们公共 API 的名字（用户脚本的 traceback 里出现的是 mmdm.*Error）。
        # 它退场了，换成更严的一条：点出**我们的**拒绝类型那一行，并且与 CLI 同码。
        refusal_lines = [line for line in p.stderr.splitlines() if line.startswith("mmdm.")]
        self.assertEqual(
            refusal_lines, ["mmdm.UnknownOperatorError: [FAIL] unknown operator: no_such_operator"],
            "Python 侧必须点出我们命名的拒绝类型（不是通用的 KeyError）且文本与 CLI 相同：" + p.stderr)
        cli = run_mmdm("no_such_operator")
        self.assertEqual(cli.returncode, 2, "CLI 对未知算子的拒绝码变了：" + cli.stdout + cli.stderr)
        self.assertEqual(p.returncode, cli.returncode,
                         "同一个拒绝在两条前端上必须同码（票 27）：Python=%d CLI=%d"
                         % (p.returncode, cli.returncode))

    def test_failed_operator_raises_runtime_error_with_result(self):
        # 非法参数让算子返回 ok=false（而不是参数校验异常）-> 按约定抛 RuntimeError，result 挂在异常上。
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

    def test_invoke_operator_is_not_available_headless(self):
        script = self.write_script("invoke_op.py", """\
import mmdm

mmdm.invoke_operator("version")
""")
        p = run_mmdm("-b", "--python", script)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("NotImplementedError", p.stderr)

    def test_missing_script_exits_nonzero(self):
        missing = os.path.join(self.tmp, "definitely-missing.py")
        p = run_mmdm("-b", "--python", missing)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("[FAIL]", p.stderr + p.stdout)

    def test_batch_requires_python_option(self):
        p = run_mmdm("-b")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--python", p.stderr + p.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
