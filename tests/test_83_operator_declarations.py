#!/usr/bin/env python3
"""算子自己声明的那三件事（poll / 可见性 / 写编辑数据）与「执行路径是一次调用的参数」。

判的是行为与集合，不是措辞：

* 一个算子能在执行前被问「在这个上下文里能跑吗」；答否时给一行具名理由，**且不执行**
  （退出码 2，磁盘上不留任何产物 —— 连半个文件都没有）。
* 缺窗口 / 缺会话 / 缺约束图三种情形各有自己的理由，且三种都能被**同一个**前端 API 问到。
* execute 与 invoke 是同一次调用的参数，默认 execute；两条路产出的编辑仍然逐位相同。
* 交互上下文能复制成一份可变副本、改一个字段当这一次调用用，原上下文不受影响；副本**绕不过** poll。
* 同一句拒绝只有一处实现（句子的原文从跑着的二进制里读回来，不在这个文件里抄一遍）。
"""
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
             "declared in src/operators/CMakeLists.txt")

#: 该单测二进制的总检查数（与 tests/test_32_invoke_identity.py 里的那个数同源）。
UNIT_CHECKS = 60

#: 被判的三件事之所以必须可见的地方：单测二进制把它们一行一行打出来。
DECL_PREFIX = "decl: "


def source_files(root):
    found = []
    for base, _dirs, names in os.walk(os.path.join(root, "src")):
        for name in names:
            if name.endswith((".cpp", ".h")):
                found.append(os.path.join(base, name))
    return sorted(found)


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def locate(root, needle):
    """这句拒绝写在哪些源文件里（相对路径）。"""
    return sorted(os.path.relpath(path, root).replace(os.sep, "/")
                  for path in source_files(root) if needle in read(path))


def run_unit(name):
    """跑单测二进制（它验的正是「真的交互入口」），返回它的输出与退出码。"""
    out_dir = os.path.join(WORK, name)
    shutil.rmtree(out_dir, ignore_errors=True)
    os.makedirs(out_dir, exist_ok=True)
    argv = [UNIT, MODEL, MOTION, out_dir, BONE, FRAME,
            "0.25", "-0.5", "0.125", "0.0", "0.0", "0.25881905", "0.96592583"]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc, proc.stdout + proc.stderr


def decl_lines(text):
    """单测二进制打出来的那几行（不论过没过），每行剥掉 'decl: ' 前缀。"""
    out = []
    for line in text.splitlines():
        for tag in ("[ ok ] ", "[FAIL] "):
            if line.startswith(tag + DECL_PREFIX):
                out.append(line[len(tag) + len(DECL_PREFIX):])
                break
    return out


def ran(text):
    """其中**过了**的那几行。"""
    return [line[len("[ ok ] " + DECL_PREFIX):] for line in text.splitlines()
            if line.startswith("[ ok ] " + DECL_PREFIX)]


def reason_after(lines, marker):
    for line in lines:
        if line.startswith(marker):
            return line[len(marker):].strip()
    return ""


def sentence_of(reason):
    """把 '<算子名>: refusing: …' 里的那半句取出来：那是**源码里那一个字面量**。"""
    at = reason.find(": refusing: ")
    return reason[at + len(": refusing: "):] if at >= 0 else ""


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
    """Python 前端：它不自己判断「这个算子在这儿能不能用」，问算子的上下文规则。"""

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
        #   这一串参数里有 --model/--motion/--output，而交互那条路不收这三个名字 ⇒ **先**开口的是算子的
        #   路的规则（"路的规则"排在"上下文的规则"之前，见 registry.h 那张冻结的顺序）。它点名的是那条
        #   参数与它为什么没有位置 —— 那一句话比"缺窗口"多一层信息，所以这里判的是它。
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
        #   同一串参数（带 --model/--motion/--output）在交互那条路上先撞上**路的规则**：于是它落在
        #   FlagScopeError 那一档（机读出口的 python_module.refusals 里那一个，承诺 exit_code 2）。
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
        #   另一面：不带那三个名字时，交互那条路上没有路的规则可说 ⇒ 前端问的是算子自己的上下文规则，
        #   答否的是"缺一个窗口"。与上面两条一起，"先问谁"这件事才真的是那个冻结的顺序。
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
    """注册表那一侧：三种缺上下文的具名理由、拒绝 = 什么都没做、执行路径参数、上下文副本。"""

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


class OneSentencePerMissingThing(unittest.TestCase):
    """同一句拒绝不许在前端各写一份：句子的原文从跑着的二进制里读回来，不在这个文件里抄一遍。"""

    @classmethod
    def setUpClass(cls):
        _proc, text = run_unit("sentences")
        lines = decl_lines(text)
        cls.reasons = [
            reason_after(lines, "no window is a named reason of its own: "),
            reason_after(lines, "no session is a named reason of its own: "),
            reason_after(lines, "no constraint graph is a named reason of its own: "),
        ]

    def test_each_refusal_sentence_is_written_in_exactly_one_source_file(self):
        sentences = [sentence_of(r) for r in self.reasons]
        self.assertEqual(len([r for r in sentences if r]), 3, sentences)
        for sentence in sentences:
            files = locate(ROOT, sentence)
            self.assertEqual(files, ["src/operators/registry.cpp"],
                             "this refusal sentence was written in %s: one copy per front end drifts into two versions of the same thing" % files)

    def test_the_scan_really_covered_the_source_tree(self):
        files = source_files(ROOT)
        self.assertGreaterEqual(len(files), 150, "only %d source files were scanned" % len(files))

    def test_putting_a_second_copy_into_a_front_end_is_caught(self):
        """反证：把那句拒绝复制进一个前端文件之后，这条判据必须点出它。"""
        stage = os.path.join(TMP, "src-copy")
        shutil.rmtree(stage, ignore_errors=True)
        shutil.copytree(os.path.join(ROOT, "src"), os.path.join(stage, "src"))
        reason = sentence_of(self.reasons[0])
        self.assertTrue(reason)
        self.assertEqual(locate(stage, reason), ["src/operators/registry.cpp"],
                         "the control group (the unmodified copy) is red to begin with: this criterion has no resolving power")
        with open(os.path.join(stage, "src", "cli", "main.cpp"), "a",
                  encoding="utf-8", newline="\n") as handle:
            handle.write("\n// %s\n" % reason)
        self.assertEqual(locate(stage, reason), ["src/cli/main.cpp", "src/operators/registry.cpp"],
                         "after copying that refusal into the front end the criterion did not go red: it did not find the second one")


if __name__ == "__main__":
    unittest.main(verbosity=2)
