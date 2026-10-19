#!/usr/bin/env python3
import os
import shutil
import subprocess
import sys
import unittest

import tmp_root

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
UNIT = os.path.join(BUILD, "motion_edit_invoke_identity_test.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
BONE = "左足ＩＫ"
FRAME = "15"
TRANSLATION = "0.25,-0.5,0.125"
TMP = tmp_root.tmp_dir("t83-operator-declarations")
WORK = os.path.join(TMP, "unit")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is motion_edit_invoke_identity_test, "
             "declared in the test tier of src/operators/CMakeLists.txt")

UNIT_CHECKS = 60

DECL_PREFIX = "decl: "


def run_unit(name):
    out_dir = os.path.join(WORK, name)
    shutil.rmtree(out_dir, ignore_errors=True)
    os.makedirs(out_dir, exist_ok=True)
    argv = [UNIT, MODEL, MOTION, out_dir, BONE, FRAME,
            "0.25", "-0.5", "0.125", "0.0", "0.0", "0.25881905", "0.96592583"]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc, proc.stdout + proc.stderr


def decl_lines(text):
    out = []
    for line in text.splitlines():
        for tag in ("[ ok ] ", "[FAIL] "):
            if line.startswith(tag + DECL_PREFIX):
                out.append(line[len(tag) + len(DECL_PREFIX):])
                break
    return out


def ran(text):
    return [line[len("[ ok ] " + DECL_PREFIX):] for line in text.splitlines()
            if line.startswith("[ ok ] " + DECL_PREFIX)]


def reason_after(lines, marker):
    for line in lines:
        if line.startswith(marker):
            return line[len(marker):].strip()
    return ""


def run_mmdm(*argv):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


def text_of(proc):
    return proc.stdout + proc.stderr


def write_script(name, body):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def edit_call(entry, output_path):
    return ("mmdm.{entry}('motion_set_key', model={model!r}, motion={motion!r}, output={output!r}, "
            "bone={bone!r}, frame={frame!r}, translation={translation!r})".format(
                entry=entry, model=MODEL, motion=MOTION, output=output_path, bone=BONE,
                frame=FRAME, translation=TRANSLATION))


class TheScriptFrontEndAsksTheOperator(unittest.TestCase):

    def test_the_positive_control_writes_the_product(self):
        out = os.path.join(TMP, "control.vmd")
        if os.path.exists(out):
            os.remove(out)
        script = write_script("control.py", "import mmdm\n" + edit_call("execute_operator", out) + "\n")
        proc = run_mmdm("-b", "--python", script)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(os.path.isfile(out),
                        "the positive control did not write a product either: then this criterion cannot prove 'a refusal leaves no product behind': %s" % text_of(proc))

    def test_a_refused_invoke_exits_two_and_produces_no_artefact_at_all(self):
        out = os.path.join(TMP, "must_not_exist.vmd")
        if os.path.exists(out):
            os.remove(out)
        script = write_script("refused.py",
                              "import mmdm\n" + edit_call("invoke_operator", out) + "\n")
        proc = run_mmdm("-b", "--python", script)
        self.assertEqual(proc.returncode, 2,
                         "the refusal has to be exit code 2 (a refusal = nothing was done):\n%s" % text_of(proc))
        self.assertFalse(os.path.exists(out),
                         "the refused call left a product behind (not even half a file is allowed): %s" % out)
        self.assertIn("refusing", text_of(proc),
                      "the refusal has to be one named reason, not one vague refusal:\n%s" % text_of(proc))
        # 这一串参数带 --model/--motion/--output，交互那条路不收它们 ⇒ 先开口的是路的规则（registry.h 冻结的顺序）。
        self.assertIn("not accepted by the interactive entry", text_of(proc),
                      "this refusal has to name the parameter that has no place here:\n%s" % text_of(proc))

    def test_the_refusal_carries_the_shared_code_and_one_named_line(self):
        out = os.path.join(TMP, "caught.vmd")
        if os.path.exists(out):
            os.remove(out)
        script = write_script("caught.py", (
            "import mmdm\n"
            "try:\n"
            "    " + edit_call("invoke_operator", out) + "\n"
            "except BaseException as exc:\n"
            "    print('EXC', type(exc).__name__)\n"
            "    print('EXIT_CODE', getattr(exc, 'exit_code', '<none>'))\n"
            "    print('CLASS_EXIT_CODE', getattr(type(exc), 'exit_code', '<none>'))\n"
            "    print('TEXT', exc)\n"
            "    payload = getattr(exc, 'result', None)\n"
            "    print('RESULT_OK', payload['ok'] if payload else '<none>')\n"
            "    for line in (payload['log'] if payload else []):\n"
            "        print('LOG', line)\n"))
        proc = run_mmdm("-b", "--python", script)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        fields = {}
        for line in proc.stdout.splitlines():
            key, sep, value = line.partition(" ")
            if sep:
                fields.setdefault(key, []).append(value)
        self.assertEqual(fields.get("EXC", ["<missing>"])[0], "FlagScopeError",
                         "a parameter the interactive way does not take names the flag-scope refusal class:\n%s"
                         % text_of(proc))
        self.assertEqual(fields["EXIT_CODE"][0], "2",
                         "the exit_code read across processes must be the 2 of that same exit-code table")
        self.assertEqual(fields["CLASS_EXIT_CODE"][0], "2",
                         "exit_code must be a class attribute (what the criterion judges is the kind of the exception, not the bookkeeping at raise time)")
        self.assertEqual(fields["RESULT_OK"][0], "False", "a refusal must be ok=false")
        text = fields["TEXT"][0]
        self.assertEqual(fields["LOG"], [text],
                         "result.log must be exactly that line (the same line the CLI prints)")
        self.assertEqual(len(fields["LOG"]), 1, "the refusal says one single thing:\n%s" % text_of(proc))
        self.assertFalse(os.path.exists(out), "a refused call must not leave a product behind")

    def test_the_missing_window_is_still_answered_when_no_way_rule_speaks_first(self):
        script = write_script("no_window_only.py", (
            "import mmdm\n"
            "try:\n"
            "    mmdm.invoke_operator('motion_set_key', bone=%r, frame=%r, translation=%r)\n"
            "except BaseException as exc:\n"
            "    print('EXC', type(exc).__name__, getattr(exc, 'exit_code', '<none>'))\n"
            "    print('TEXT', exc)\n" % (BONE, FRAME, TRANSLATION)))
        proc = run_mmdm("-b", "--python", script)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("ContextRefusedError 2", proc.stdout,
                      "with no way rule to speak first the context rule answers (a missing window):\n%s"
                      % text_of(proc))
        self.assertIn("window", proc.stdout,
                      "that refusal has to name what is missing (here it is the window):\n%s" % text_of(proc))

    def test_an_operator_without_an_interactive_entry_is_not_a_refusal(self):
        script = write_script("no_entry.py", "import mmdm\nmmdm.invoke_operator('version')\n")
        proc = run_mmdm("-b", "--python", script)
        self.assertNotEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("no interactive entry", text_of(proc),
                      "this front end has no such entry, it is not 'the argument was wrong':\n%s" % text_of(proc))
        self.assertNotIn("ContextRefusedError", text_of(proc),
                         "no such entry is not a refusal:\n%s" % text_of(proc))


class TheRegistryAsksAndRefuses(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = run_unit("declarations")
        cls.decl = decl_lines(cls.text)
        cls.ran = ran(cls.text)

    def test_the_unit_binary_ran_every_check(self):
        self.assertTrue(os.path.isfile(UNIT), "%s was not built (%s)" % (UNIT, UNIT_HINT))
        self.assertEqual(self.proc.returncode, 0, self.text)
        self.assertIn("%d/%d 检查通过" % (UNIT_CHECKS, UNIT_CHECKS), self.text)

    def assert_ran(self, needle):
        self.assertTrue(any(needle in line for line in self.ran),
                        "the criterion never reached %r (it reads the lines the unit-test binary prints):\n%s" % (needle, self.text))

    def test_the_three_missing_context_reasons_are_three_named_sentences(self):
        window = reason_after(self.decl, "no window is a named reason of its own: ")
        session = reason_after(self.decl, "no session is a named reason of its own: ")
        graph = reason_after(self.decl, "no constraint graph is a named reason of its own: ")
        self.assertTrue(window and session and graph, "all three named reasons have to be reached: %s" % self.text)
        self.assertEqual(len({window, session, graph}), 3,
                         "a missing window / a missing session / a missing constraint graph are three things, not one sentence said three times: %s" % self.text)
        for reason, missing in ((window, "window"), (session, "session"), (graph, "constraint graph")):
            self.assertIn(missing, reason,
                          "every sentence has to name the one thing it is missing (%s): %r" % (missing, reason))
        for check in ("no window is a named reason of its own: ",
                      "no session is a named reason of its own: ",
                      "no constraint graph is a named reason of its own: ",
                      "the three missing-context reasons are three different sentences",
                      "a complete context makes both context rules say yes"):
            self.assert_ran(check)

    def test_a_context_rule_that_says_no_is_exit_two_and_nothing_happened(self):
        for check in ("a context rule that says no exits 2 with exactly that one line: ",
                      "the refused call recorded nothing and changed no byte of the session"):
            self.assert_ran(check)

    def test_the_execution_path_is_a_parameter_and_execute_is_the_default(self):
        for check in ("a call without an execution path runs the headless entry: ",
                      "the same call with path=invoke ran: ",
                      "execute and invoke through the one call API still produce the same bytes"):
            self.assert_ran(check)

    def test_a_copied_context_is_usable_and_cannot_get_around_the_context_rules(self):
        for check in ("a copied context carries the changed field and the host's context is untouched",
                      "a copy of a session-less context is still refused (no override back door around the context rules)"):
            self.assert_ran(check)

    def test_the_declared_sets_are_what_the_registry_reports(self):
        for check in ("exactly these entries answer whether the context is enough (",
                      "exactly the entries that write edit data declare it (",
                      "exactly the acceptance instruments are internal (",
                      "one status -> exit code table (0 judged yes / 1 judged no / 2 refused / 3 no entry)"):
            self.assert_ran(check)


#  这一格判不了的事（2026-10，判据不读源码之后）：这里原来把三句拒绝腔逐句当成针，在 src/ 全树里数
#  它在几个文件里出现过。它拦的是「同一句拒绝被前端又抄了一份，两份从此各自漂移」。抄没抄只有源码文本
#  说得清：两份一模一样的副本在前端打出来的每一个字都与一份实现打出来的一样，没有任何读数能分开它们。
#  所以那一族判据（三句各在哪几个文件里 + 扫描面自身的那条自检 + 往前端抄一份的控制臂）随扫描一起删掉。
#  仍然由读数守着的那半：三句是三个不同的句子、每句点名它缺的那一样（上面那条，读的是器械打出来的
#  那几行）。这里从此没人守「这三句只在算子层写了一份」。


if __name__ == "__main__":
    unittest.main(verbosity=2)
