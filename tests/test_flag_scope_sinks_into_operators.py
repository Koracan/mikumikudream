#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 06（.scratch/gui-motion-editing/issues/06-flag-scope-sinks-into-operators.md）：
flag 适用域守卫**下沉到算子层** —— 算子在注册时声明自己接受哪些 flag，校验只有一个入口。

改前的洞（基线上实测过，见 §反证 C 的记录）：表挂在两处 —— CLI 前端按**算子名字** if/else 逐个点名，
以及 bake/report 算子自己。dump_bones（mmdm_eval）与 physics_probe 没有自守卫，而 mmdm_eval 不能反向
依赖 mmdm_report，于是**从 Python 调用**这两条越界组合是**静默成功**的：

    execute_operator("dump_bones", ... substeps="4")      # 不给 --profile -> ok=True
    execute_operator("physics_probe", ... instances="2")  # 不给 --synthetic -> ok=True

而且产物与"不给那条 flag"**逐位相同**（cmp 复测）—— 绿的是"什么都没判过"。

改后：算子在工厂里声明 op.flag_scope_error（唯一一份表仍是 src/core/flag_scope.{h,cpp}），
mmdm::run_operator() 是 CLI / Python / 将来 GUI 的**同一个入口**（validate_params -> 声明 -> execute）。

本文件钉五件事：
  ① 从 Python 调越界组合 => FlagScopeError（RuntimeError 子类），exit_code=2，str(exc) 与 CLI 的
     stderr 行**逐字相同**，result 是 ok=false 的同一形状；**未捕获**时 mmdm -b --python 的
     进程退出码也是 2（与 CLI 同码，tech lead 裁决 1）—— 捕获住之后进程码由脚本自己决定；
  ② 拒绝 = 什么都没做（不建目录、不写半个产物文件）；
  ③ 正对照：正确用法下这些 flag 仍然真的生效（不是"把功能关掉"）；
  ④ 结构钉：表只有 core 那两份文件；CLI 前端不再按算子名字调表；四个算子的工厂都真的写了声明；
  ⑤ physics_selftest --profile 仍是**点名 WARN**（ok=true、没有 exit_code）—— 唯一一条例外不许被"统一"掉。

反证（手工做一次、记录在票面；本文件本身不含"临时开关"）：
  A 删掉某个算子的声明（op.flag_scope_error 置空）=> ①/② 对应用例当场红（回到静默成功）；
  B 放宽 bake 的 --output/--output-dir 判据 => 那条用例红（rc/ok 回到成功）；
  C 对**基线二进制**跑本文件 => ①/② 全红（Python 侧静默成功），这就是这张票的价值证明。

测试缝：CLI 子进程 + 嵌入 CPython（mmdm -b --python）；产物写在 build/test-tmp/t06-flag-scope 下。
注意 Python 侧的参数名就是命令行名字（含连字符），所以 --output-dir / --h1-mode 这类只能 **{...} 传。
"""
import json
import os
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "t06-flag-scope")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CHAIN = os.path.join(FIXTURES, "chain-hang.pmx")
CHAIN_MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
DROP = os.path.join(FIXTURES, "single-body-drop.pmx")
PROFILE = os.path.join(ROOT, "profiles", "stable.json")

# 探针脚本：把"调用算子的结果/异常"打成可断言的字段行。同一个脚本在旧二进制上跑就是"静默成功"。
PY_PROBE = """import mmdm

try:
    RESULT = CALL_EXPR
except BaseException as exc:
    print("EXC", type(exc).__name__)
    print("EXIT_CODE", getattr(exc, "exit_code", "<none>"))
    print("BASES", ",".join(base.__name__ for base in type(exc).__mro__))
    print("TEXT", exc)
    PAYLOAD = getattr(exc, "result", None)
    print("RESULT_OK", PAYLOAD["ok"] if PAYLOAD else "<none>")
    for LINE in (PAYLOAD["log"] if PAYLOAD else []):
        print("LOG", LINE)
else:
    print("EXC", "<none>")
    print("EXIT_CODE", "<none>")
    print("TEXT", "<none>")
    print("RESULT_OK", RESULT["ok"])
    for LINE in RESULT["log"]:
        print("LOG", LINE)
"""

PROBE_KEYS = ("EXC", "EXIT_CODE", "BASES", "TEXT", "RESULT_OK", "LOG")


def run_mmdm(*argv, timeout=600):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


def out_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def text_of(proc):
    return proc.stdout + proc.stderr


def parse_probe(proc):
    """把探针脚本的字段行切成 {字段: [值, ...]}（LOG 会有多行）。"""
    fields = {}
    for line in proc.stdout.splitlines():
        key, sep, value = line.partition(" ")
        if not sep or key not in PROBE_KEYS:
            continue
        fields.setdefault(key, []).append(value)
    return fields


def run_call(expr, script_name="probe.py"):
    """把 `mmdm.execute_operator(...)` 表达式交给嵌入 CPython 跑，返回 (proc, fields)。"""
    script = out_path(script_name)
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(PY_PROBE.replace("CALL_EXPR", expr))
    proc = run_mmdm("-b", "--python", script)
    return proc, parse_probe(proc)


def manifest_path():
    """bake 一份 manifest.json 当输入（越界用例需要一份真实清单）；失败直接抛断言。"""
    cached = out_path("drop/manifest.json")
    if os.path.exists(cached):
        return cached
    target = out_path("drop")
    shutil.rmtree(target, ignore_errors=True)
    proc = run_mmdm("bake", "--model", DROP, "--output-dir", target, "--profile", PROFILE, "--end", "5")
    assert proc.returncode == 0, text_of(proc)
    return cached


class PythonPathRefusalTest(unittest.TestCase):
    """① 从 Python 调越界组合：同一个拒绝、同一段文本、等价的可断言结果。"""

    def assert_refused(self, proc, fields, flag, requirement):
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(fields.get("EXC", ["<missing>"])[0], "FlagScopeError",
                         "越界组合必须抛 FlagScopeError（改前这里是 \"<none>\"，即静默成功）：\n" + text_of(proc))
        self.assertEqual(fields["EXIT_CODE"][0], "2", "Python 侧的等价表达必须带着 CLI 的 rc=2")
        self.assertEqual(fields["RESULT_OK"][0], "False", "拒绝必须是 ok=false")
        self.assertIn("RuntimeError", fields["BASES"][0],
                      "必须仍是 RuntimeError 的子类：既有脚本的 except RuntimeError 不许被打破")
        line = fields["TEXT"][0]
        self.assertTrue(line.startswith("[FAIL] "), line)
        self.assertIn(flag, line)
        self.assertIn(requirement, line, "报错必须说清它需要什么才能生效")
        self.assertIn("no effect", line)
        self.assertEqual(fields["LOG"], [line], "result.log 必须就是那一行（与 CLI 打印的同一行）")

    def test_dump_bones_substeps_without_profile_is_refused_from_python(self):
        target = out_path("py-db-noprofile.jsonl")
        if os.path.exists(target):
            os.remove(target)
        expr = ("mmdm.execute_operator(\"dump_bones\", model=%r, motion=%r, start=\"0\", end=\"20\", "
                "output=%r, substeps=\"4\")") % (CHAIN, CHAIN_MOTION, target)
        proc, fields = run_call(expr, "probe-dump-bones.py")
        self.assert_refused(proc, fields, "--substeps", "--profile")
        self.assertFalse(os.path.exists(target), "拒绝的运行不许留下半个产物")

    def test_physics_probe_instances_without_synthetic_is_refused_from_python(self):
        target = out_path("py-pp-instances.json")
        if os.path.exists(target):
            os.remove(target)
        expr = ("mmdm.execute_operator(\"physics_probe\", model=%r, frames=\"3\", output=%r, "
                "instances=\"2\")") % (CHAIN, target)
        proc, fields = run_call(expr, "probe-physics-probe.py")
        self.assert_refused(proc, fields, "--instances", "--synthetic")
        self.assertFalse(os.path.exists(target), "拒绝的运行不许留下半个产物")

    def test_report_h1_mode_with_verify_is_refused_from_python(self):
        expr = ("mmdm.execute_operator(\"report\", verify=%r, **{\"h1-mode\": \"replay\"})"
                % manifest_path())
        proc, fields = run_call(expr, "probe-report.py")
        self.assert_refused(proc, fields, "--h1-mode", "--artifacts")

    def test_bake_both_destinations_refused_from_python_leaves_nothing_behind(self):
        one = out_path("py-dst-a")
        two = out_path("py-dst-b")
        for path in (one, two):
            shutil.rmtree(path, ignore_errors=True)
        expr = ("mmdm.execute_operator(\"bake\", model=%r, **{\"output\": %r, \"output-dir\": %r}, "
                "profile=%r, end=\"5\")") % (DROP, one, two, PROFILE)
        proc, fields = run_call(expr, "probe-bake.py")
        self.assert_refused(proc, fields, "--output and --output-dir", "--output")
        self.assertFalse(os.path.exists(one), "--output 的目录被建了")
        self.assertFalse(os.path.exists(two), "--output-dir 的目录被建了")


class CliAndPythonAgreeTest(unittest.TestCase):
    """② CLI 与 Python 的拒绝必须是**同一个判定**：rc=2、同一行文本（逐字）。"""

    def assert_same_refusal(self, cli, fields, flag):
        self.assertEqual(cli.returncode, 2, text_of(cli))
        self.assertEqual(cli.stdout, "", "拒绝时 stdout 不许有半行绿色输出")
        cli_line = cli.stderr.strip()
        self.assertTrue(cli_line.startswith("[FAIL] "), cli.stderr)
        self.assertIn(flag, cli_line)
        self.assertEqual(fields["EXIT_CODE"][0], "2", "CLI rc 与 Python exit_code 必须是同一个数")
        self.assertEqual(fields["TEXT"][0], cli_line, "CLI stderr 与 Python 的异常文本必须逐字相同")
        self.assertEqual(fields["LOG"], [cli_line])

    def test_dump_bones_refusal_is_the_same_on_both_front_ends(self):
        target = out_path("agree-db.jsonl")
        cli = run_mmdm("dump_bones", "--model", CHAIN, "--motion", CHAIN_MOTION, "--start", "0", "--end", "20",
                       "--output", target, "--substeps", "4")
        expr = ("mmdm.execute_operator(\"dump_bones\", model=%r, motion=%r, start=\"0\", end=\"20\", "
                "output=%r, substeps=\"4\")") % (CHAIN, CHAIN_MOTION, target)
        _, fields = run_call(expr, "probe-db-agree.py")
        self.assert_same_refusal(cli, fields, "--substeps")

    def test_physics_probe_refusal_is_the_same_on_both_front_ends(self):
        target = out_path("agree-pp.json")
        cli = run_mmdm("physics_probe", "--model", CHAIN, "--frames", "3", "--output", target,
                       "--instances", "2")
        expr = ("mmdm.execute_operator(\"physics_probe\", model=%r, frames=\"3\", output=%r, "
                "instances=\"2\")") % (CHAIN, target)
        _, fields = run_call(expr, "probe-pp-agree.py")
        self.assert_same_refusal(cli, fields, "--instances")

    def test_report_refusal_is_the_same_on_both_front_ends(self):
        manifest = manifest_path()
        cli = run_mmdm("report", "--verify", manifest, "--h1-mode", "replay")
        expr = ("mmdm.execute_operator(\"report\", verify=%r, **{\"h1-mode\": \"replay\"})" % manifest)
        _, fields = run_call(expr, "probe-report-agree.py")
        self.assert_same_refusal(cli, fields, "--h1-mode")

    def test_bake_refusal_is_the_same_on_both_front_ends(self):
        one = out_path("agree-dst-a")
        two = out_path("agree-dst-b")
        cli = run_mmdm("bake", "--model", DROP, "--output", one, "--output-dir", two,
                       "--profile", PROFILE, "--end", "5")
        expr = ("mmdm.execute_operator(\"bake\", model=%r, **{\"output\": %r, \"output-dir\": %r}, "
                "profile=%r, end=\"5\")") % (DROP, one, two, PROFILE)
        _, fields = run_call(expr, "probe-bake-agree.py")
        self.assert_same_refusal(cli, fields, "--output and --output-dir")


class PositiveControlTest(unittest.TestCase):
    """③ 正对照：正确用法下 flag 仍然**真的生效**（证明不是把功能关掉），并且没有 exit_code。"""

    def assert_ok(self, proc, fields):
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(fields.get("EXC", ["<missing>"])[0], "<none>", text_of(proc))
        self.assertEqual(fields["RESULT_OK"][0], "True", text_of(proc))

    def test_dump_bones_with_a_profile_still_honors_substeps(self):
        dumps = []
        for substeps in ("2", "4"):
            target = out_path("ok-db-%s.jsonl" % substeps)
            expr = ("mmdm.execute_operator(\"dump_bones\", model=%r, motion=%r, start=\"0\", end=\"20\", "
                    "output=%r, profile=\"stable\", substeps=%r)") % (CHAIN, CHAIN_MOTION, target, substeps)
            proc, fields = run_call(expr, "probe-ok-db-%s.py" % substeps)
            self.assert_ok(proc, fields)
            self.assertTrue(os.path.isfile(target), expr)
            with open(target, "rb") as handle:
                dumps.append(handle.read())
        self.assertNotEqual(dumps[0], dumps[1], "--substeps 2 与 4 的产物必须不同（否则就是被忽略了）")

    def test_physics_probe_instances_still_works_with_synthetic(self):
        target = out_path("ok-pp-instances.json")
        expr = ("mmdm.execute_operator(\"physics_probe\", synthetic=\"collision-demo\", frames=\"3\", "
                "output=%r, instances=\"1\")") % target
        proc, fields = run_call(expr, "probe-ok-pp.py")
        self.assert_ok(proc, fields)
        with open(target, encoding="utf-8") as handle:
            self.assertEqual(len(json.load(handle)["instances"]), 1)

    def test_bake_with_a_single_destination_still_works(self):
        target = out_path("ok-bake")
        shutil.rmtree(target, ignore_errors=True)
        expr = ("mmdm.execute_operator(\"bake\", model=%r, **{\"output-dir\": %r}, profile=%r, end=\"5\")"
                % (DROP, target, PROFILE))
        proc, fields = run_call(expr, "probe-ok-bake.py")
        self.assert_ok(proc, fields)
        self.assertTrue(os.path.isfile(os.path.join(target, "manifest.json")), expr)

    def test_report_verify_still_works(self):
        expr = "mmdm.execute_operator(\"report\", verify=%r)" % manifest_path()
        proc, fields = run_call(expr, "probe-ok-report.py")
        self.assert_ok(proc, fields)
        self.assertTrue(any("[OK] report --verify" in line for line in fields["LOG"]), fields["LOG"])

    def test_physics_selftest_profile_stays_a_named_warning_not_a_refusal(self):
        # ⑤ 唯一一条例外：--profile 退成**点名 WARN**（证据 tests/test_01_cli.py:116/126/175 断言 rc=0）。
        # 它**不**声明 flag_scope_error；谁把它也"统一"成拒绝，这条就红。
        expr = "mmdm.execute_operator(\"physics_selftest\", substeps=\"2\", profile=\"builtin\")"
        proc, fields = run_call(expr, "probe-ok-selftest.py")
        self.assert_ok(proc, fields)
        warnings = [line for line in fields["LOG"] if line.startswith("[WARN] --profile")]
        self.assertEqual(len(warnings), 1, fields["LOG"])
        self.assertIn("NO effect", warnings[0])
        self.assertEqual(fields["EXIT_CODE"], ["<none>"], "这条不是拒绝，不该有 exit_code")


class UncaughtRefusalExitCodeTest(unittest.TestCase):
    """裁决 1：「未捕获的拒绝」必须让**进程**也以 rc=2 结束（与 CLI 同码）。

    捕获住 → 进程码由脚本自己决定（逃生口）；别的未捕获异常 → 仍然是 1。
    反向的混淆同样不许：catch 住拒绝之后再崩在别处，也必须还是 1。
    """

    TARGET = os.path.join(TMP, "rc2.jsonl")

    def script(self, name, body):
        path = out_path(name)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(body)
        return path

    def scope_call(self):
        return ('mmdm.execute_operator("dump_bones", model=%r, motion=%r, start="0", end="20", '
                'output=%r, substeps="4")' % (CHAIN, CHAIN_MOTION, self.TARGET))

    def test_uncaught_refusal_makes_the_batch_process_exit_two(self):
        if os.path.exists(self.TARGET):
            os.remove(self.TARGET)
        script = self.script("rc-uncaught.py", "import mmdm\n\n" + self.scope_call() + "\n")
        proc = run_mmdm("-b", "--python", script)
        cli = run_mmdm("dump_bones", "--model", CHAIN, "--motion", CHAIN_MOTION, "--start", "0", "--end", "20",
                       "--output", self.TARGET, "--substeps", "4")
        self.assertEqual(cli.returncode, 2, text_of(cli))
        self.assertEqual(proc.returncode, 2,
                         "未捕获的拒绝必须与 CLI 同码 rc=2（不是 Python 的通用 1）：\n" + text_of(proc))
        self.assertIn("FlagScopeError", proc.stderr)
        self.assertIn(cli.stderr.strip(), proc.stderr, "traceback 里必须有与 CLI 逐字相同的那一行")
        self.assertFalse(os.path.exists(self.TARGET), "拒绝的运行不许留下半个产物")

    def test_caught_refusal_leaves_the_exit_code_to_the_script(self):
        body = ("import mmdm\n\ntry:\n    " + self.scope_call() +
                "\nexcept mmdm.FlagScopeError as exc:"
                "\n    assert exc.exit_code == 2, exc.exit_code"
                "\n    print(\"CAUGHT exit_code=%s\" % exc.exit_code)\n")
        script = self.script("rc-caught.py", body)
        proc = run_mmdm("-b", "--python", script)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("CAUGHT exit_code=2", proc.stdout)

    def test_an_unrelated_uncaught_exception_still_exits_one(self):
        script = self.script("rc-valueerror.py", "raise ValueError('boom')\n")
        proc = run_mmdm("-b", "--python", script)
        self.assertEqual(proc.returncode, 1, "脚本自己崩了是 1，不许被当成拒绝：\n" + text_of(proc))
        self.assertIn("ValueError", proc.stderr)

    def test_catching_the_refusal_then_crashing_still_exits_one(self):
        body = ("import mmdm\n\ntry:\n    " + self.scope_call() +
                "\nexcept mmdm.FlagScopeError:\n    pass\n"
                "raise ValueError('a different failure after catching the refusal')\n")
        script = self.script("rc-catch-then-crash.py", body)
        proc = run_mmdm("-b", "--python", script)
        self.assertEqual(proc.returncode, 1,
                         "catch 住拒绝之后再崩在别处必须还是 1（反方向的混淆同样不许）：\n" + text_of(proc))
        self.assertIn("ValueError", proc.stderr)


class TableLocationTest(unittest.TestCase):
    """④ 结构钉：表只有一份、CLI 不再按算子名字查表、四个算子都真的写了声明。"""

    def read(self, relative):
        with open(os.path.join(ROOT, relative), encoding="utf-8") as handle:
            return handle.read()

    def test_the_scope_table_lives_in_mmdm_core_and_nowhere_else(self):
        for path in ("src/core/flag_scope.h", "src/core/flag_scope.cpp"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, path)), path)
        for path in ("src/report/flag_scope.h", "src/report/flag_scope.cpp"):
            self.assertFalse(os.path.isfile(os.path.join(ROOT, path)),
                             "%s 必须已经搬走：两份会漂的清单正是本票要消灭的东西" % path)

    def test_the_cli_front_end_no_longer_looks_the_table_up_by_operator_name(self):
        text = self.read("src/cli/main.cpp")
        for name in ("report_flag_scope_error", "bake_flag_scope_error", "dump_bones_flag_scope_error",
                     "physics_probe_flag_scope_error", 'name == "report"', 'name == "dump_bones"',
                     'name == "physics_probe"', 'name == "bake"'):
            self.assertNotIn(name, text, "CLI 前端不许再按算子名字点名调表：%s" % name)
        self.assertIn("mmdm::run_operator(", text, "CLI 必须走那个唯一入口")

    def test_every_guarded_operator_declares_its_flag_scope(self):
        # 声明写在**算子自己的工厂**里（这正是本票的重点）。删掉任意一条 -> 这条红；
        # 把它改成恒返回空串 -> 上面的行为用例红（票面的反证 A）。
        for path, factory in (("src/report/report_operator.cpp", "report_flag_scope_error"),
                              ("src/bake/bake_operator.cpp", "bake_flag_scope_error"),
                              ("src/eval/dump_bones_operator.cpp", "dump_bones_flag_scope_error"),
                              ("src/physics/physics_probe_operator.cpp", "physics_probe_flag_scope_error")):
            text = self.read(path)
            self.assertIn("op.flag_scope_error = %s;" % factory, text,
                          "%s 必须声明 %s" % (path, factory))

    def test_physics_selftest_deliberately_declares_nothing(self):
        text = self.read("src/operators/physics_selftest_operator.cpp")
        self.assertNotIn("op.flag_scope_error =", text,
                         "physics_selftest 的 --profile 是点名 WARN（rc=0），声明成拒绝会打破既有用例")


if __name__ == "__main__":
    unittest.main(verbosity=2)
