#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import unittest

import tmp_root

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("t06-flag-scope")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CHAIN = os.path.join(FIXTURES, "chain-hang.pmx")
CHAIN_MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
DROP = os.path.join(FIXTURES, "single-body-drop.pmx")
PROFILE = os.path.join(ROOT, "profiles", "stable.json")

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


def run_mmdm(*argv):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


def out_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def text_of(proc):
    return proc.stdout + proc.stderr


def parse_probe(proc):
    fields = {}
    for line in proc.stdout.splitlines():
        key, sep, value = line.partition(" ")
        if not sep or key not in PROBE_KEYS:
            continue
        fields.setdefault(key, []).append(value)
    return fields


def run_call(expr, script_name="probe.py"):
    script = out_path(script_name)
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(PY_PROBE.replace("CALL_EXPR", expr))
    proc = run_mmdm("-b", "--python", script)
    return proc, parse_probe(proc)


def manifest_path():
    cached = out_path("drop/manifest.json")
    if os.path.exists(cached):
        return cached
    target = out_path("drop")
    shutil.rmtree(target, ignore_errors=True)
    proc = run_mmdm("bake", "--model", DROP, "--output-dir", target, "--profile", PROFILE, "--end", "5")
    assert proc.returncode == 0, text_of(proc)
    return cached


class PythonPathRefusalTest(unittest.TestCase):
    def assert_refused(self, proc, fields, flag, requirement):
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(fields.get("EXC", ["<missing>"])[0], "FlagScopeError",
                         "an out-of-range combination must raise FlagScopeError (before the change this was \"<none>\", i.e. silent success):\n" + text_of(proc))
        self.assertEqual(fields["EXIT_CODE"][0], "2", "the equivalent expression on the Python side must carry the CLI's rc=2")
        self.assertEqual(fields["RESULT_OK"][0], "False", "a refusal must be ok=false")
        self.assertIn("RuntimeError", fields["BASES"][0],
                      "it must still be a subclass of RuntimeError: the except RuntimeError of the existing scripts must not be broken")
        line = fields["TEXT"][0]
        self.assertTrue(line.startswith("[FAIL] "), line)
        self.assertIn(flag, line)
        self.assertIn(requirement, line, "the error message must say what it needs in order to take effect")
        self.assertIn("no effect", line)
        self.assertEqual(fields["LOG"], [line], "result.log must be exactly that line (the same line the CLI prints)")

    def test_dump_bones_substeps_without_profile_is_refused_from_python(self):
        target = out_path("py-db-noprofile.jsonl")
        if os.path.exists(target):
            os.remove(target)
        expr = ("mmdm.execute_operator(\"dump_bones\", model=%r, motion=%r, start=\"0\", end=\"20\", "
                "output=%r, substeps=\"4\")") % (CHAIN, CHAIN_MOTION, target)
        proc, fields = run_call(expr, "probe-dump-bones.py")
        self.assert_refused(proc, fields, "--substeps", "--profile")
        self.assertFalse(os.path.exists(target), "a refused run must not leave half a product behind")

    def test_physics_probe_instances_without_synthetic_is_refused_from_python(self):
        target = out_path("py-pp-instances.json")
        if os.path.exists(target):
            os.remove(target)
        expr = ("mmdm.execute_operator(\"physics_probe\", model=%r, frames=\"3\", output=%r, "
                "instances=\"2\")") % (CHAIN, target)
        proc, fields = run_call(expr, "probe-physics-probe.py")
        self.assert_refused(proc, fields, "--instances", "--synthetic")
        self.assertFalse(os.path.exists(target), "a refused run must not leave half a product behind")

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
        self.assertFalse(os.path.exists(one), "the --output directory was created")
        self.assertFalse(os.path.exists(two), "the --output-dir directory was created")


class CliAndPythonAgreeTest(unittest.TestCase):
    def assert_same_refusal(self, cli, fields, flag):
        self.assertEqual(cli.returncode, 2, text_of(cli))
        self.assertEqual(cli.stdout, "", "on refusal stdout must not carry half a line of green output")
        cli_line = cli.stderr.strip()
        self.assertTrue(cli_line.startswith("[FAIL] "), cli.stderr)
        self.assertIn(flag, cli_line)
        self.assertEqual(fields["EXIT_CODE"][0], "2", "the CLI rc and the Python exit_code must be the same number")
        self.assertEqual(fields["TEXT"][0], cli_line, "the CLI stderr and the Python exception text must be word for word identical")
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
        self.assertNotEqual(dumps[0], dumps[1], "the products of --substeps 2 and 4 must differ (otherwise it was ignored)")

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
        expr = "mmdm.execute_operator(\"physics_selftest\", substeps=\"2\", profile=\"builtin\")"
        proc, fields = run_call(expr, "probe-ok-selftest.py")
        self.assert_ok(proc, fields)
        warnings = [line for line in fields["LOG"] if line.startswith("[WARN] --profile")]
        self.assertEqual(len(warnings), 1, fields["LOG"])
        self.assertIn("NO effect", warnings[0])
        self.assertEqual(fields["EXIT_CODE"], ["<none>"], "this one is not a refusal, it must not carry an exit_code")


class UncaughtRefusalExitCodeTest(unittest.TestCase):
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
                         "an uncaught rejection must use the same code as the CLI, rc=2 (not Python's generic 1):\n" + text_of(proc))
        self.assertIn("FlagScopeError", proc.stderr)
        self.assertIn(cli.stderr.strip(), proc.stderr, "the traceback must hold the line that is word for word identical to the CLI's")
        self.assertFalse(os.path.exists(self.TARGET), "a refused run must not leave half a product behind")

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
        self.assertEqual(proc.returncode, 1, "the script crashing on its own is 1 and must not be taken for a rejection:\n" + text_of(proc))
        self.assertIn("ValueError", proc.stderr)

    def test_catching_the_refusal_then_crashing_still_exits_one(self):
        body = ("import mmdm\n\ntry:\n    " + self.scope_call() +
                "\nexcept mmdm.FlagScopeError:\n    pass\n"
                "raise ValueError('a different failure after catching the refusal')\n")
        script = self.script("rc-catch-then-crash.py", body)
        proc = run_mmdm("-b", "--python", script)
        self.assertEqual(proc.returncode, 1,
                         "crashing somewhere else after catching the rejection must still be 1 (conflating it the other way round is equally forbidden):\n" + text_of(proc))
        self.assertIn("ValueError", proc.stderr)


class TableLocationTest(unittest.TestCase):
    def read(self, relative):
        with open(os.path.join(ROOT, relative), encoding="utf-8") as handle:
            return handle.read()

    def test_the_scope_table_lives_in_mmdm_core_and_nowhere_else(self):
        for path in ("src/core/flag_scope.h", "src/core/flag_scope.cpp"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, path)), path)
        for path in ("src/report/flag_scope.h", "src/report/flag_scope.cpp"):
            self.assertFalse(os.path.isfile(os.path.join(ROOT, path)),
                             "%s must already have been moved away: two lists that can drift apart are exactly what this rule exists to eliminate" % path)

    def test_the_cli_front_end_no_longer_looks_the_table_up_by_operator_name(self):
        text = self.read("src/cli/main.cpp")
        for name in ("report_flag_scope_error", "bake_flag_scope_error", "dump_bones_flag_scope_error",
                     "physics_probe_flag_scope_error", 'name == "report"', 'name == "dump_bones"',
                     'name == "physics_probe"', 'name == "bake"'):
            self.assertNotIn(name, text, "the CLI front end must no longer dispatch on the operator name: %s" % name)
        self.assertIn("mmdm::call_operator(", text, "the CLI must go through that single entry point")

    def test_every_guarded_operator_declares_its_flag_scope(self):
        #   dump_bones 是一个名字两条路那一条：它那一份声明是**无头那一半**（实现与它自己的 flag
        #   适用域都住 src/eval/dump_bones_operator.cpp，判词仍住 src/core/flag_scope.cpp 唯一一处），
        #   另一条路的声明（名字、一句话、并集参数表与上下文的规则）住在会话那张表那一行 —— 两半在
        #   安装期按名字合成一条算子。所以这里读的是**那一半自己交出来的声明**：判的还是同一件事，
        #   这条算子自己声明了属于它那半个"路的规则"（而不是由命令行那条路按名字查表）。
        for path, factory in (("src/report/report_operator.cpp", "report_flag_scope_error"),
                              ("src/bake/bake_operator.cpp", "bake_flag_scope_error"),
                              ("src/eval/dump_bones_operator.cpp", "dump_bones_flag_scope_error"),
                              ("src/physics/physics_probe_operator.cpp", "physics_probe_flag_scope_error")):
            text = self.read(path)
            self.assertIn("op.rules_of_the_way = %s;" % factory, text,
                          "%s must declare %s" % (path, factory))

    def test_physics_selftest_deliberately_declares_nothing(self):
        text = self.read("src/physics/physics_selftest_operator.cpp")
        self.assertNotIn("op.rules_of_the_way =", text,
                         "the --profile of physics_selftest is a named WARN (rc=0); declaring it a refusal would break the existing cases")



#   ---- 开关那一类值的 off 那一半：期望值取自**出口**，不在这条判据里再手抄一份名单 ----


#: "拒绝"那一档的码（与 CLI / Python 面同一个数）。
REFUSED = 2


def fold(text, limit=220):
    return " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())[:limit]


def gate_switch_halves():
    """这一类值的两支拼法，取自**闸那句人话**：一次真的 `bake --physics maybe --substeps 1`。

    那句话的形状是 `--physics must be a switch (on/1/true/yes, or off/0/false/no) (got 'maybe')` ——
    两支都在里面，所以"这一类值收什么"的读法只有一处：出口。-> (on 那一支, off 那一支)
    """
    proc = run_mmdm("bake", "--model", DROP, "--physics", "maybe", "--substeps", "1")
    if proc.returncode != REFUSED:
        raise AssertionError("the parameter table did not refuse that text (rc=%d): %s"
                             % (proc.returncode, text_of(proc)))
    text = text_of(proc)
    at = text.find("must be a switch (")
    if at < 0:
        raise AssertionError("the refusal does not say which kind of value this parameter takes: %s" % fold(text))
    body = text[at + len("must be a switch ("):]
    body = body[:body.find(")")] if ")" in body else body
    halves = {"on": None, "off": None}
    for group in body.split(", or "):
        spellings = [piece.strip() for piece in group.split("/") if piece.strip()]
        for half in halves:
            if half in spellings:
                halves[half] = spellings
    if halves["on"] is None or halves["off"] is None:
        raise AssertionError("the refusal does not report both halves of this type: %r" % body)
    return halves["on"], halves["off"]


def bake_with_physics_and_substeps(spelling):
    """一次真的 bake：`--physics <那段文本>` 配 `--substeps 2`。-> (码, 那两行输出)"""
    target = out_path("scope-physics-%s" % spelling.replace("/", "_"))
    shutil.rmtree(target, ignore_errors=True)
    proc = run_mmdm("bake", "--model", DROP, "--output-dir", target, "--profile", PROFILE, "--end", "5",
                    "--physics", spelling, "--substeps", "2")
    return proc.returncode, text_of(proc)


def off_half_problems(off_spellings, readings):
    """off 那一半的每一个拼法配 `--substeps`：必须由**这条规则**具名拒掉（点名 `--physics` 与 `--substeps`）。

    漏掉一个拼法的后果不是"少拒一次"：那一跑会按 physics off 走完，而 `--substeps` 只改记账、改不了
    任何一帧 —— 绿码会被读成"这几个参数被用上了"（这条拒绝存在的理由正是这个）。
    """
    problems = []
    if not off_spellings:
        problems.append("no off spelling was read from the exit => this criterion judges nothing")
    for spelling in off_spellings:
        row = readings.get(spelling)
        if row is None:
            problems.append("--physics %r was not read at all" % spelling)
            continue
        code, blob = row
        if code != REFUSED:
            problems.append("--physics %r with --substeps 2 answered rc=%d instead of being refused with %d: that"
                            " run takes no substep at all, so --substeps was dropped silently (%s)"
                            % (spelling, code, REFUSED, fold(blob)))
            continue
        if "must be a switch" in blob:
            problems.append("--physics %r with --substeps 2 was refused by the parameter table instead of by the"
                            " rule about flags that would have no effect (%s)" % (spelling, fold(blob)))
            continue
        for needle in ("--substeps", "--physics"):
            if needle not in blob:
                problems.append("refusing --physics %r with --substeps 2 does not name %r (%s)"
                                % (spelling, needle, fold(blob)))
    return problems


def on_half_problems(on_spellings, readings):
    """on 那一半的每一个拼法配 `--substeps`：那一跑照旧能跑（`--substeps` 真的会被用上 ⇒ 不许拒绝）。"""
    problems = []
    if not on_spellings:
        problems.append("no on spelling was read from the exit => this criterion judges nothing")
    for spelling in on_spellings:
        row = readings.get(spelling)
        if row is None:
            problems.append("--physics %r was not read at all" % spelling)
            continue
        code, blob = row
        if code != 0:
            problems.append("--physics %r with --substeps 2 answered rc=%d: that combination is honored, so it has"
                            " to run (%s)" % (spelling, code, fold(blob)))
    return problems


class TheOffHalfOfASwitchComesFromTheTypeTest(unittest.TestCase):
    """off 那一半的拼法不许由这条规则自己抄一份：期望值取自**出口**，读法是把 `--substeps` 一起给。

    这条规则（`src/core/flag_scope.cpp`）判的是"`--physics` 被点成 off 了、而 `--substeps` 因此没有任何
    效果"。它抄一份 off 名单就会**漂**：表里多一个拼法而抄本没跟上 ⇒ `bake --physics <那个拼法> --substeps …`
    过闸、按 physics off 跑完，把那几个参数静默丢掉。所以这一条的两支拼法从**闸那句人话**里读
    （那句话是"这一类值收什么"的唯一出处），并逐个真的跑一次。
    """

    @classmethod
    def setUpClass(cls):
        cls.on_spellings, cls.off_spellings = gate_switch_halves()
        cls.readings = dict((spelling, bake_with_physics_and_substeps(spelling))
                            for spelling in cls.on_spellings + cls.off_spellings)
        print("[T06-SCOPE] the exit reports this type as on=%r off=%r; one bake each with --substeps 2 gave %r"
              % (cls.on_spellings, cls.off_spellings,
                 dict((spelling, code) for spelling, (code, _blob) in sorted(cls.readings.items()))))

    def test_the_readings_cover_the_two_halves_the_exit_reports(self):
        self.assertTrue(self.on_spellings and self.off_spellings,
                        "the exit reported no on/off pair for this type: %r / %r"
                        % (self.on_spellings, self.off_spellings))
        self.assertEqual(sorted(self.readings), sorted(self.on_spellings + self.off_spellings))

    def test_every_off_spelling_with_substeps_is_refused_by_the_rule(self):
        problems = off_half_problems(self.off_spellings, self.readings)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_on_spelling_with_substeps_still_runs(self):
        problems = on_half_problems(self.on_spellings, self.readings)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_half_list_missing_one_spelling_turns_it_red_and_names_it(self):
        #   反证（纯函数那一层）：把某一段 off 拼法读成"跑完了"（= 这一处的名单少一个拼法的后果：
        #   --substeps 被静默丢掉）⇒ 必须红并点名那一段文本。
        self.assertEqual(off_half_problems(self.off_spellings, self.readings), [],
                         "the positive control is not green => this counter-evidence proves nothing")
        spelling = self.off_spellings[-1]
        broken = dict(self.readings)
        broken[spelling] = (0, "[OK] bake (model 'x', 3 bones, frames 0..5, profile 'stable' v2,"
                               " 2 substep(s), physics off)")
        problems = off_half_problems(self.off_spellings, broken)
        self.assertTrue(problems, "%r read as a run that dropped --substeps stayed green" % spelling)
        self.assertIn(spelling, " ".join(problems))
        self.assertIn("--substeps", " ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
