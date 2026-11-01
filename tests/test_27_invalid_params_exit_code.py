#!/usr/bin/env python3
"""一条拒绝在脚本那一面的形状：具名类型、exit_code=2、一句话、ok=false，未接住时进程退那个码。

这一份原来还判「命令行与 Python 前端逐字节同一句、同一个码」：命令行不再按名字跑算子，那句话在命令行
这一侧已经不存在了，那几条随之退场（同一条事实现在由「这一段脚本自己交回的那一句与出口声明的那一类与
那一个码对上」判）。原来那几族按算子帮助页读参数表的判据也随帮助页的退场删了：这个版本没有一条算子的
帮助页，参数表只住在 --api-json 里。
"""
# -*- coding: utf-8 -*-
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_script_support  # noqa: E402
import tmp_root  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("t27-invalid-params")

FAIL_MARK = "[FAIL] "
UNKNOWN_MARK = "unknown operator: "
SENTINEL_FLAG = "zzz_not_a_parameter"

PROBE = """import mmdm

try:
    RESULT = CALL_EXPR
except BaseException as exc:
    print("EXC", type(exc).__name__)
    print("EXIT_CODE", getattr(exc, "exit_code", "<none>"))
    print("CLASS_EXIT_CODE", getattr(type(exc), "exit_code", "<none>"))
    print("BASES", ",".join(base.__name__ for base in type(exc).__mro__))
    print("TEXT", exc)
    payload = getattr(exc, "result", None)
    print("RESULT_OK", payload["ok"] if payload else "<none>")
    for line in (payload["log"] if payload else []):
        print("LOG", line)
else:
    print("EXC", "<none>")
    print("EXIT_CODE", "<none>")
    print("CLASS_EXIT_CODE", "<none>")
    print("TEXT", "<none>")
    print("RESULT_OK", RESULT["ok"])
    for line in RESULT["log"]:
        print("LOG", line)
"""

PROBE_KEYS = ("EXC", "EXIT_CODE", "CLASS_EXIT_CODE", "BASES", "TEXT", "RESULT_OK", "LOG")


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def write_text(name, body):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def run_in_an_empty_directory(script):
    work = os.path.join(TMP, "empty-cwd")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    proc = subprocess.run([MMDM, "python", script], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=work)
    return proc, sorted(os.listdir(work))


def probe_call(expr, name):
    script = write_text(name, PROBE.replace("CALL_EXPR", expr))
    proc, left = run_in_an_empty_directory(script)
    fields = {}
    for line in (proc.stdout or "").splitlines():
        key, sep, value = line.partition(" ")
        if not sep or key not in PROBE_KEYS:
            continue
        fields.setdefault(key, []).append(value)
    return proc, fields, left


def registry_exit():
    proc = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)
    if proc.returncode != 0:
        raise AssertionError("mmdm --api-json is not green (rc=%d): %s" % (proc.returncode, fold(text_of(proc))))
    return json.loads(proc.stdout)


DECLARED_REFUSALS = dict((str(row["exception"]), int(row["exit_code"]))
                         for row in (registry_exit().get("python_module") or {}).get("refusals") or [])


def case_refusals():
    return (
        dict(name="a required parameter is missing",
             call="mmdm.invoke_operator('generate_fixtures')",
             exception="InvalidParamsError",
             needle="requires --output-dir",
             key_error=True),
        dict(name="a parameter no declaration carries",
             call="mmdm.invoke_operator('state', %s='1')" % SENTINEL_FLAG,
             exception="InvalidParamsError",
             needle="has no parameter --" + SENTINEL_FLAG,
             key_error=True),
        dict(name="an operator name nobody registered",
             call="mmdm.invoke_operator('no_such_operator_at_all')",
             exception="UnknownOperatorError",
             needle=UNKNOWN_MARK + "no_such_operator_at_all",
             key_error=True),
        dict(name="the session refuses the name it was given",
             call="mmdm.invoke_operator('set_frame', frame='99999')",
             exception="ContextRefusedError",
             needle="99999",
             key_error=False),
    )


class TheRefusalIsOneNamedThingTest(unittest.TestCase):

    def test_each_refusal_is_a_declared_type_with_the_declared_code_and_one_bare_line(self):
        for case in case_refusals():
            with self.subTest(refusal=case["name"]):
                proc, fields, left = probe_call(case["call"], "refusal_%s.py" % abs(hash(case["name"])))
                self.assertEqual(proc.returncode, 0, "%s: a caught refusal leaves the script at 0:\n%s"
                                 % (case["name"], text_of(proc)))
                self.assertEqual(left, [], "%s: the refused run left a file behind: %s" % (case["name"], left))
                self.assertEqual(fields.get("EXC", ["<missing>"])[0], case["exception"],
                                 "%s: the module has to raise %s:\n%s"
                                 % (case["name"], case["exception"], text_of(proc)))
                self.assertEqual(fields["EXIT_CODE"][0], "2",
                                 "%s: the exit_code read across processes must be the refusal code 2" % case["name"])
                self.assertEqual(fields["CLASS_EXIT_CODE"][0], "2",
                                 "%s: exit_code must be a class attribute" % case["name"])
                self.assertEqual(2, DECLARED_REFUSALS.get(case["exception"]),
                                 "%s: %s is not declared as a refusal class with code 2 in --api-json (%r)"
                                 % (case["name"], case["exception"], DECLARED_REFUSALS))
                if case["key_error"]:
                    self.assertIn("KeyError", fields["BASES"][0],
                                  "%s: the base class must still be KeyError for the existing scripts"
                                  % case["name"])
                line = fields["TEXT"][0]
                self.assertTrue(line.startswith(FAIL_MARK),
                                "%s: the refusal text must be the bare line the product writes: %r"
                                % (case["name"], line))
                self.assertIn(case["needle"], line,
                              "%s: the refusal does not name what it refused (%r): %r"
                              % (case["name"], case["needle"], line))
                self.assertEqual(fields["RESULT_OK"][0], "False", "%s: a refusal must be ok=false" % case["name"])
                self.assertEqual(fields["LOG"], [line],
                                 "%s: result.log must be exactly that one line" % case["name"])


class AnUncaughtRefusalIsTheProcessCodeTest(unittest.TestCase):

    def test_every_uncaught_refusal_exits_two_and_names_its_class(self):
        for at, case in enumerate(case_refusals()):
            with self.subTest(refusal=case["name"]):
                script = write_text("uncaught_%d.py" % at, "import mmdm\n" + case["call"] + "\n")
                proc, left = run_in_an_empty_directory(script)
                self.assertEqual(proc.returncode, 2,
                                 "%s: an uncaught refusal must leave the script at 2, it left %d:\n%s"
                                 % (case["name"], proc.returncode, text_of(proc)))
                self.assertIn("mmdm." + case["exception"], proc.stderr,
                              "%s: the traceback must name the module-qualified refusal type:\n%s"
                              % (case["name"], proc.stderr))
                self.assertIn(case["needle"], proc.stderr,
                              "%s: the traceback must carry the line that names what was refused:\n%s"
                              % (case["name"], proc.stderr))
                self.assertEqual(left, [], "%s: the refused run left a file behind: %s" % (case["name"], left))

    def test_an_unrelated_uncaught_exception_still_exits_one(self):
        script = write_text("valueerror.py", "raise ValueError('boom')\n")
        proc, _left = run_in_an_empty_directory(script)
        self.assertEqual(proc.returncode, 1,
                         "the script crashing on its own is 1, it must not be taken for a refusal:\n"
                         + text_of(proc))
        self.assertIn("ValueError", proc.stderr)


class PositiveControlTest(unittest.TestCase):

    def test_a_valid_call_still_works_and_carries_no_exit_code(self):
        proc, fields, left = probe_call("mmdm.invoke_operator('state')", "ok_state.py")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(left, [], "a valid call left a file behind: %s" % left)
        self.assertEqual(fields["EXC"][0], "<none>", text_of(proc))
        self.assertEqual(fields["RESULT_OK"][0], "True", text_of(proc))
        self.assertEqual(fields["EXIT_CODE"], ["<none>"], "success is not a refusal, it must not carry an exit_code")


if __name__ == "__main__":
    unittest.main(verbosity=2)
