#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import build_link_set                                # noqa: E402
import portable_common as portable                    # noqa: E402
import tmp_root                                        # noqa: E402
import test_128_two_python_exports as two_exports      # noqa: E402
import test_135_the_windowless_host_edits as windowless  # noqa: E402
from api_json_support import operator_face  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WINDOWED_EXE = os.environ.get("MMDM_GUI_EXE") or os.path.join(ROOT, "build", "mmdm_gui.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
TMP = tmp_root.tmp_dir("t137-absent-interface-layer")

ABSENT_LAYER_MARK = two_exports.LAYER_MARK
#: 那一句具名理由的家：一份编译单元、一张声明、一个库。它由库边界保证，不由读源码保证。
SENTENCE_UNIT = "src/operators/registry.cpp"
SENTENCE_HEADER = "src/operators/registry.h"
SENTENCE_HOME = "mmdm_operators"
SENTENCE_LIBRARY = "mmdm_operators.lib"
#: 那个叶子链的是它，不是反过来（那条边的方向由 test_143 判），所以它的编译单元读到 registry.h 也不算读者。
BELOW_THE_LEAF = ("mmdm_core",)
#: 界面层那一套工具：它的名字出现在哪个目标的链接闭包里，那个目标就带着界面层。
TOOLKIT_PREFIX = "qt6"
THE_WINDOWS_OWN_NAMES = windowless.THE_WINDOWS_OWN_NAMES
UNKNOWN_OPERATOR_MARK = windowless.UNKNOWN_OPERATOR_MARK
REFUSED_CODE = 2
FAIL_MARK = "[FAIL] "
HOST_IMPORT_PROBE = ("print('BEFORE')\n"
                     "import mmdm_gui\n"
                     "print('AFTER')\n")
IMPORT_STOPPED_CODE = 1


def fold(text, limit=700):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def bare(line):
    text = (line or "").strip()
    return text[len(FAIL_MARK):] if text.startswith(FAIL_MARK) else text


def as_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def write_file(name, body):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def run_mmdm(*argv):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)




def imports_of(exe):
    """一个 exe 的导入表（dumpbin /dependents：它运行时会把哪些模块载进来）。"""
    if not os.path.isfile(exe):
        raise AssertionError("%s was not built: its import table is the evidence and this machine has none"
                             " (run mise run build first -- that is not a skip, it is a missing criterion)" % exe)
    tool, tried = portable.find_dumpbin(ROOT)
    if tool is None:
        raise AssertionError("dumpbin is not on this machine (tried: %s): the import table is the evidence, and"
                             " without that tool this criterion has none" % "; ".join(tried))
    modules, blob = portable.dumpbin_dependents(tool, exe)
    if not modules:
        raise AssertionError("dumpbin read no imported module out of %s: %s" % (exe, fold(blob)))
    return modules


def sentence_home_problems(links, unit=SENTENCE_UNIT, home=SENTENCE_HOME):
    carriers = links.compilers_of(unit)
    if carriers == [home]:
        return []
    return ["%s is compiled by %s; the sentence about the missing layer has one home (%s), and a second target"
            " compiling it keeps a copy of that sentence that can say something else"
            % (unit, carriers or "no target at all", home)]


def fallback_link_problems(links, header=SENTENCE_HEADER, home=SENTENCE_HOME, library=SENTENCE_LIBRARY,
                           below=BELOW_THE_LEAF):
    problems = []
    readers = [target for target in links.header_dependents(header) if target not in below]
    if not readers:
        problems.append("no target compiles against %s: the sentence has no reader at all, and this criterion"
                        " would judge nothing" % header)
    for target in readers:
        if target == home:
            continue
        linked = [os.path.basename(item).lower() for item in links.libraries_linked_by(target)]
        if library.lower() not in linked:
            problems.append("%s compiles against %s and its link line is %s: every fallback borrows that one"
                            " sentence by linking %s, so that edge has to be declared there"
                            % (target, header, links.libraries_linked_by(target) or "(empty)", library))
    return problems


def toolkit_hits(names, prefix=TOOLKIT_PREFIX):
    return sorted(name for name in names if os.path.basename(name).lower().startswith(prefix))


def closure_problems(links, target, prefix=TOOLKIT_PREFIX):
    """这个目标的链接闭包里出现了界面层那一套工具的名字。"""
    closure = links.library_closure(target)
    hits = toolkit_hits(closure)
    if not hits:
        return [], closure
    return (["%s's link closure carries %s: the interface layer's toolkit is in the windowless product's link"
             " closure (it came in through %s), so this front end is no longer a windowless one"
             % (target, hits, [closure[hit] for hit in hits])], closure)


def imports_problems(modules, prefix=TOOLKIT_PREFIX):
    problems = []
    if not modules:
        problems.append("the import table came back empty: this reading found no module at all, so it cannot say"
                        " anything about what is absent from it")
        return problems
    hits = toolkit_hits(modules, prefix)
    if hits:
        problems.append("the windowless build imports %s: the interface layer's toolkit is in the image, so this"
                        " program is not a windowless one any more (its import table is %s)"
                        % (hits, modules))
    return problems




def absent_exit_problems(returncode, stdout, stderr):
    return two_exports.import_refusal_problems(returncode, stdout, stderr)


def host_exit_problems(answer):
    problems = []
    if answer.get("refused"):
        problems.append("the whole request was refused on a host with no interface layer (exit_code=%r):"
                        " the refusal has to land on that one capability, not on the request: %s"
                        % (answer.get("exit_code"), fold(answer.get("refusal") or answer.get("text"))))
    code = as_int(answer.get("exit_code"), -1)
    if code != IMPORT_STOPPED_CODE:
        problems.append("a script whose import of the interface layer's exit failed answered exit_code=%r"
                        " (ran, judged no: %d): %s"
                        % (answer.get("exit_code"), IMPORT_STOPPED_CODE, fold(answer.get("text"))))
    text = answer.get("text") or ""
    if "BEFORE" not in text:
        problems.append("the script's first line did not run, so 'the import failed' cannot be told apart"
                        " from 'nothing ran': %s" % fold(text))
    if "AFTER" in text:
        problems.append("the line after that import ran: the failure is not at import time: %s" % fold(text))
    sentence = (text or "") + "\n" + (answer.get("traceback") or "")
    if two_exports.NOT_FOUND_MARK in sentence:
        problems.append("that failure says %r, which is the interpreter's own 'no such name' sentence: it"
                        " cannot tell a misspelled name from 'this version has no such layer': %s"
                        % (two_exports.NOT_FOUND_MARK, fold(sentence)))
    if "mmdm_gui" not in sentence:
        problems.append("that failure does not name the module that is not here: %s" % fold(sentence))
    if ABSENT_LAYER_MARK not in sentence:
        problems.append("that failure does not say which layer this front end has not got (the named fact"
                        " %r): %s" % (ABSENT_LAYER_MARK, fold(sentence)))
    return problems


def nothing_done_problems(before, after):
    problems = []
    if not before:
        problems.append("the session state was empty => 'nothing was done' judges nothing")
    for key in sorted(set(before) | set(after)):
        if before.get(key) != after.get(key):
            problems.append("a refusal moved the session's %r: %r -> %r"
                            % (key, before.get(key), after.get(key)))
    return problems


def path_taking_problems(with_path, without_path, after, required_param):
    problems = []
    if as_int(with_path.get("exit_code"), -1) != 0 or not with_path.get("ok"):
        problems.append("the action that takes a path did not run with an explicit path (exit=%r ok=%r):"
                        " %s" % (with_path.get("exit_code"), with_path.get("ok"),
                                 fold(with_path.get("refusal") or with_path.get("text") or "<nothing>")))
    if as_int(after.get("bones"), 0) < 1:
        problems.append("after that action the session still holds no model (bones=%r): 'the action really"
                        " ran' judges nothing" % after.get("bones"))
    code = as_int(without_path.get("exit_code"), -1)
    if code != REFUSED_CODE:
        problems.append("the same action without a path answered exit_code=%r (a refusal means nothing was"
                        " done: %d): %s"
                        % (without_path.get("exit_code"), REFUSED_CODE,
                           fold(without_path.get("refusal") or without_path.get("text") or "<nothing>")))
    sentence = without_path.get("refusal") or without_path.get("text") or ""
    if required_param and required_param not in sentence:
        problems.append("that refusal does not name the parameter this row declares as required (%r): %s"
                        % (required_param, fold(sentence)))
    return problems



CAPABILITY_PROBE = ("import mmdm\n"
                    "CASES = %r\n"
                    "for _name, _params in CASES:\n"
                    "    try:\n"
                    "        mmdm.invoke_operator(_name, **_params)\n"
                    "        print('RAN', _name, ':: 0 ::')\n"
                    "    except BaseException as exc:\n"
                    "        print('SAID', _name, '::', getattr(exc, 'exit_code', '<none>'), '::',"
                    " str(exc))\n")


def table_rows():
    """产品自己报的那张算子表（--api-json 那一族出口）：不读源码，也不借别人的读法。"""
    return operator_face()


def wanted_names():
    return sorted(THE_WINDOWS_OWN_NAMES)


def required_params_of(name):
    entry = operator_face().get(name)
    if entry is None:
        return []
    return [str(param.get("name", "")) for param in entry.get("params") or [] if param.get("required")]


class TheFrontEndWithNoInterfaceLayerReadings(object):

    cache = None

    @classmethod
    def readings(cls):
        if cls.cache is not None:
            return cls.cache
        os.makedirs(TMP, exist_ok=True)
        rows = table_rows()
        wants = wanted_names()
        if not wants:
            raise AssertionError("this criterion names no operator of the interface layer => it would"
                                 " spin on nothing")
        imported = run_mmdm("-b", "--python", write_file("import_probe.py",
                                                        "print('BEFORE')\n"
                                                        "import mmdm_gui\n"
                                                        "print('AFTER')\n"))
        probe = write_file("capability_probe.py",
                           CAPABILITY_PROBE % [[name, windowless.params_for(name)] for name in wants])
        cli = run_mmdm("-b", "--python", probe)
        cli_rows = {}
        for line in (cli.stdout or "").splitlines():
            parts = line.split(" :: ", 2)
            if len(parts) != 3 or not parts[0].startswith(("RAN ", "SAID ")):
                continue
            verdict, name = parts[0].split(" ", 1)
            cli_rows[name] = (0 if verdict == "RAN" else as_int(parts[1], -1), bare(parts[2]))
        host = windowless.WindowlessHost("t137-absent-interface-layer").start()
        try:
            control = host.action("state")
            before = windowless.state_of(control)
            refused = dict((name, host.action(name, windowless.params_for(name))) for name in wants)
            after = windowless.state_of(host.action("state"))
            script = host.ask({"op": "run_script", "script": HOST_IMPORT_PROBE})
            script_after = windowless.state_of(host.action("state"))
            with_path = host.action("open_model", {"path": MODEL})
            model_state = windowless.state_of(host.action("state"))
            without_path = host.action("open_model", {})
        finally:
            host.stop()
        cls.cache = {
            "rows": rows,
            "wanted_names": wants,
            "import": imported,
            "cli_rows": cli_rows,
            "control": control,
            "before": before,
            "refused": refused,
            "after": after,
            "run_script": script,
            "script_after": script_after,
            "with_path": with_path,
            "model_state": model_state,
            "without_path": without_path,
        }
        return cls.cache


class ThisFrontEndHasNoInterfaceLayerAtItsExitTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheFrontEndWithNoInterfaceLayerReadings.readings()
        proc = cls.data["import"]
        print("[T137] import mmdm_gui on the command line front end: rc=%s :: %s"
              % (proc.returncode, fold(proc.stderr)))

    def test_the_import_fails_by_name_right_away_and_nothing_after_it_ran(self):
        proc = self.data["import"]
        problems = absent_exit_problems(proc.returncode, proc.stdout, proc.stderr)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertNotEqual(proc.returncode, 0, fold(proc.stdout + proc.stderr))

    def test_the_same_sentence_is_read_at_import_time_on_the_host_with_no_interface_layer(self):
        problems = host_exit_problems(self.data["run_script"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_that_import_failure_did_nothing(self):
        problems = nothing_done_problems(self.data["after"], self.data["script_after"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_control_arm_runs_where_the_row_only_needs_the_session(self):
        self.assertEqual(as_int(self.data["control"].get("exit_code"), -1), 0,
                         "the state row was refused on the host with no interface layer: %s"
                         % fold(self.data["control"].get("refusal") or ""))

    def test_the_interpreter_sentence_and_a_toothless_refusal_turn_it_red_and_name_it(self):
        problems = absent_exit_problems(1, "BEFORE\n", "ImportError: No module named 'mmdm_gui'\n")
        self.assertTrue(problems, "the interpreter's own no-such-name sentence passed for the named refusal")
        self.assertIn(two_exports.NOT_FOUND_MARK, "\n".join(problems))
        real = host_exit_problems(self.data["run_script"])
        self.assertEqual(real, [], "the control arm is red to begin with: %s" % real)
        interpreter_sentence = host_exit_problems(dict(self.data["run_script"],
                                                       traceback="ImportError: No module named 'mmdm_gui'\n"))
        self.assertTrue(interpreter_sentence, "the interpreter's own no-such-name sentence passed on the"
                                             " host face too")
        self.assertIn(two_exports.NOT_FOUND_MARK, "\n".join(interpreter_sentence))
        whole_request = host_exit_problems(dict(self.data["run_script"], refused=True, exit_code=2,
                                                refusal="control_port: refusing: op 'run_script' needs the"
                                                        " session access a script is bound to"))
        self.assertTrue(whole_request, "a whole-request refusal (the shape this ticket takes away) stayed"
                                      " green")
        self.assertIn("the whole request was refused", "\n".join(whole_request))
        ran_on = host_exit_problems(dict(self.data["run_script"], text="BEFORE\nAFTER\n"))
        self.assertTrue(ran_on, "a reading where the line after the import ran stayed green")
        self.assertIn("AFTER", "\n".join(ran_on))


class TheSentenceHasOneCompiledHomeTest(unittest.TestCase):
    """那一句具名理由的家是一个库：谁要说它，只能链那个库。

    原来这一族读 src/ 全树文本：那句话只许出现在 registry.cpp（与界面层自己那份模块文档）里，五个回落
    点每处只许调用它一次、不许自己写一份。现在改判库边界与链接行：
      - registry.cpp 只被一个目标编译（第二个目标编它就是第二份那句话）；
      - 读到 registry.h 的每个目标，链接行上都有 mmdm_operators 的显式一条边（回落靠链接借它，不靠自己写）。
    """

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(build_link_set.GRAPH):
            raise AssertionError("there is no build graph at %s: the link set is the evidence and this machine has"
                                 " none (run mise run build first -- that is not a skip, it is a missing criterion)"
                                 % build_link_set.GRAPH)
        cls.links = build_link_set.LinkSet.read()

    def test_the_sentence_has_exactly_one_compiled_home(self):
        problems = sentence_home_problems(self.links)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_fallback_borrows_it_by_linking_its_home(self):
        problems = fallback_link_problems(self.links)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T137] the sentence's home: %s -> %s; readers of %s: %d target(s)"
              % (SENTENCE_UNIT, self.links.compilers_of(SENTENCE_UNIT), SENTENCE_HEADER,
                 len(self.links.header_dependents(SENTENCE_HEADER))))

    def test_a_second_compiled_copy_of_the_sentence_is_red_and_named(self):
        self.assertEqual(sentence_home_problems(self.links), [], "the control arm is red to begin with")
        problems = sentence_home_problems(self.links.with_extra_unit(SENTENCE_UNIT, "mmdm_session"))
        joined = "\n".join(problems)
        self.assertTrue(problems, "a second target compiling that sentence is still green: this criterion cannot"
                                  " see the second copy")
        self.assertIn(SENTENCE_UNIT, joined, joined)
        self.assertIn("mmdm_session", joined, joined)

    def test_a_fallback_that_drops_the_link_edge_is_red_and_named(self):
        self.assertEqual(fallback_link_problems(self.links), [], "the control arm is red to begin with")
        doctored = self.links.copy()
        doctored.targets["mmdm_session.lib"]["libraries"] = [
            item for item in doctored.targets["mmdm_session.lib"]["libraries"]
            if os.path.basename(item).lower() != SENTENCE_LIBRARY.lower()]
        problems = fallback_link_problems(doctored)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a fallback that no longer links the sentence's home is still green")
        self.assertIn("mmdm_session", joined, joined)
        self.assertIn(SENTENCE_LIBRARY, joined, joined)

    def test_a_header_nobody_reads_is_red(self):
        problems = fallback_link_problems(self.links.copy(dependencies={}))
        self.assertTrue(problems, "a tree where nothing reads %s went green: then it judged nothing"
                        % SENTENCE_HEADER)
        self.assertIn(SENTENCE_HEADER, "\n".join(problems), "\n".join(problems))


class TheWindowlessProductCarriesNoInterfaceLayerTest(unittest.TestCase):
    """无窗那个出口里没有界面层：链接闭包里没有那一套工具，导入表里也没有。

    原来这一族查的是源码文本里那句话出现在哪里；界面层**不在**这件事现在判在两个链接期事实上：
      - mmdm.exe 的链接闭包里没有 Qt（那一套工具靠库边界压根没进来）；
      - mmdm.exe 的导入表里没有 Qt6*.dll（它真的没把界面层载进来），而 mmdm_gui.exe 的导入表里有
        （否则这一条对着一张空的导入表也是绿的：那就不算判过）。
    """

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(build_link_set.GRAPH):
            raise AssertionError("there is no build graph at %s: the link closure is the evidence and this machine"
                                 " has none (run mise run build first -- that is not a skip, it is a missing"
                                 " criterion)" % build_link_set.GRAPH)
        cls.links = build_link_set.LinkSet.read()

    def test_the_windowless_products_link_closure_carries_no_qt(self):
        problems, closure = closure_problems(self.links, "mmdm.exe")
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreaterEqual(len(closure), 5,
                                "only %d librar(y/ies) are in mmdm.exe's link closure: this reading is walking"
                                " almost nothing" % len(closure))

    def test_a_library_that_links_the_interface_layer_turns_its_product_red(self):
        problems, _closure = closure_problems(self.links, "mmdm.exe")
        self.assertEqual(problems, [], "the control arm is red to begin with")
        doctored = self.links.copy()
        doctored.targets["mmdm_core.lib"]["libraries"] = (
            list(doctored.targets["mmdm_core.lib"]["libraries"]) + ["Qt6Gui.lib"])
        problems, _closure = closure_problems(doctored, "mmdm.exe")
        joined = "\n".join(problems)
        self.assertTrue(problems, "a core library that links the interface layer's toolkit is still green for the"
                                  " windowless product: this criterion cannot see the layer coming in")
        self.assertIn("Qt6Gui.lib", joined, joined)
        self.assertIn("mmdm_core.lib", joined, joined)

    def test_no_library_under_src_links_the_toolkit_itself(self):
        offenders = [(name, toolkit_hits(self.links.libraries_linked_by(name)))
                     for name in sorted(self.links.targets)
                     if toolkit_hits(self.links.libraries_linked_by(name))]
        self.assertEqual(offenders, [],
                         "these librar(y/ies) link the interface layer's toolkit directly: %s -- a library that"
                         " carries it can be linked into a windowless host" % offenders)
        self.assertGreaterEqual(len(self.links.targets), 10,
                                "only %d librar(y/ies) were read: this reading is walking almost nothing"
                                % len(self.links.targets))

    def test_the_windowless_build_imports_no_qt(self):
        modules = imports_of(MMDM)
        problems = imports_problems(modules)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T137] the windowless build's import table: %s" % modules)

    def test_the_windowed_build_does_import_it(self):
        if not os.path.isfile(WINDOWED_EXE):
            raise AssertionError("%s was not built: without it there is no reading showing that an image that does"
                                 " carry the interface layer names it in its import table (that is what makes the"
                                 " green above mean something)" % WINDOWED_EXE)
        modules = imports_of(WINDOWED_EXE)
        self.assertTrue(toolkit_hits(modules),
                        "the windowed build's import table carries no Qt either (%s): then 'the windowless build"
                        " imports no Qt' is green about a reading that cannot see Qt at all" % modules)

    def test_an_import_table_that_carries_qt_turns_it_red_and_names_it(self):
        problems = imports_problems(["KERNEL32.dll", "Qt6Core.dll", "Qt6Gui.dll"])
        joined = "\n".join(problems)
        self.assertTrue(problems, "an import table carrying the interface layer's toolkit stayed green")
        self.assertIn("Qt6Gui.dll", joined, joined)
        self.assertTrue(imports_problems([]), "an empty import table reads as 'nothing is imported': this"
                                              " criterion would be silent about everything")

def absence_problems(readings, rows):
    problems = []
    labels = sorted(set(label for row in readings for label in readings[row]))
    if len(labels) < 2:
        problems.append("only %d front end(s) were read => 'one code and one sentence everywhere' judges"
                        " nothing" % len(labels))
        return problems
    if not rows:
        problems.append("no name was read at all => this criterion judges nothing")
        return problems
    for row in sorted(rows):
        table = readings.get(row)
        if not table:
            problems.append("%s: this name was not read on any front end" % row)
            continue
        missing = [label for label in labels if label not in table]
        if missing:
            problems.append("%s: not read at %s" % (row, missing))
            continue
        codes = sorted(set(code for code, _sentence in table.values()))
        if codes != [REFUSED_CODE]:
            problems.append("%s: a name this version does not have is a refusal (exit code %d) on every"
                            " front end, and these answered %r"
                            % (row, REFUSED_CODE, dict((label, table[label][0])
                                                       for label in sorted(table))))
        sentences = sorted(set(sentence for _code, sentence in table.values()))
        if len(sentences) != 1:
            problems.append("%s: the front ends give different sentences: %r"
                            % (row, dict((label, fold(table[label][1], 200)) for label in sorted(table))))
            continue
        sentence = sentences[0]
        if not sentence:
            problems.append("%s: refused without one sentence naming it" % row)
            continue
        if UNKNOWN_OPERATOR_MARK not in sentence:
            problems.append("%s: that sentence does not say this version has no such operator: %r"
                            % (row, fold(sentence, 200)))
        if row not in sentence:
            problems.append("%s: that sentence does not name the entry the caller asked for: %r"
                            % (row, fold(sentence, 200)))
        if windowless.MISSING_WINDOW_MARK in sentence:
            problems.append("%s: that sentence says the window is missing, which is what a front end that"
                            " HAS the interface layer says: %r" % (row, fold(sentence, 200)))
    return problems


class TheSameRequestOnEveryFrontEndTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheFrontEndWithNoInterfaceLayerReadings.readings()
        cls.rows = cls.data["wanted_names"]
        cls.readings = {}
        for row in cls.rows:
            cls.readings[row] = {
                "command-line-script": cls.data["cli_rows"].get(row, (-1, "<not read>")),
                "host-with-no-interface-layer": (
                    as_int(cls.data["refused"][row].get("exit_code"), -1),
                    cls.data["refused"][row].get("refusal") or ""),
            }
        print("[T137] %r at two front ends: %r"
              % (cls.rows, dict((row, dict((label, (code, fold(sentence, 120)))
                                           for label, (code, sentence) in sorted(table.items())))
                                for row, table in sorted(cls.readings.items()))))

    def test_the_names_this_criterion_asks_about_are_named_at_all(self):
        self.assertTrue(self.rows, "this criterion names no operator of the interface layer => it spins"
                                   " on nothing")
        others = [name for name in self.data["rows"] if name not in THE_WINDOWS_OWN_NAMES]
        self.assertTrue(others, "the session declaration table came back empty => the two faces below"
                                " would judge nothing")

    def test_the_two_front_ends_give_one_code_and_one_sentence(self):
        problems = absence_problems(self.readings, self.rows)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_refusals_did_nothing_to_the_session(self):
        problems = nothing_done_problems(self.data["before"], self.data["after"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_front_end_with_another_sentence_turns_it_red_and_names_it(self):
        broken = dict((row, dict(table)) for row, table in self.readings.items())
        row = sorted(broken)[0]
        broken[row]["command-line-script"] = (broken[row]["command-line-script"][0],
                                              broken[row]["command-line-script"][1]
                                              + " (and this one words it differently)")
        problems = absence_problems(broken, self.rows)
        self.assertTrue(problems, "two different sentences on two front ends stayed green")
        self.assertIn(row, "\n".join(problems))

    def test_a_sentence_from_the_other_band_turns_it_red_and_names_it(self):
        broken = dict((row, dict(table)) for row, table in self.readings.items())
        row = sorted(broken)[0]
        sentence = "%s: refusing: this entry needs a window to run in and this call carries no" \
                   " interactive context at all (ctx == nullptr), so nothing was done" % row
        broken[row]["host-with-no-interface-layer"] = (REFUSED_CODE, sentence)
        problems = absence_problems(broken, self.rows)
        self.assertTrue(problems, "the 'the window is missing' sentence passed for 'this version has no"
                                  " such operator'")
        self.assertIn(row, "\n".join(problems))

    def test_one_front_end_with_another_code_turns_it_red_and_names_it(self):
        broken = dict((row, dict(table)) for row, table in self.readings.items())
        row = sorted(broken)[0]
        broken[row]["host-with-no-interface-layer"] = (1, broken[row]["host-with-no-interface-layer"][1])
        problems = absence_problems(broken, self.rows)
        self.assertTrue(problems, "two different codes on two front ends stayed green")
        self.assertIn(row, "\n".join(problems))

    def test_a_name_that_started_working_turns_it_red_and_names_it(self):
        broken = dict((row, dict(table)) for row, table in self.readings.items())
        row = sorted(broken)[0]
        broken[row]["host-with-no-interface-layer"] = (0, "")
        problems = absence_problems(broken, [row])
        self.assertTrue(problems, "a name that stopped being absent stayed green")
        self.assertIn(row, "\n".join(problems))


class ThePathTakingActionTakesItsOwnPathTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheFrontEndWithNoInterfaceLayerReadings.readings()
        cls.row = "open_model"
        cls.required = required_params_of(cls.row)
        print("[T137] %s declares %r as required; with a path: exit=%s bones=%s"
              % (cls.row, cls.required, cls.data["with_path"].get("exit_code"),
                 cls.data["model_state"].get("bones")))

    def test_the_declaration_names_the_path_it_takes(self):
        self.assertEqual(self.required, ["path"],
                         "%s does not declare exactly one required parameter named 'path': %r"
                         % (self.row, self.required))

    def test_it_runs_with_an_explicit_path_and_refuses_without_one(self):
        wanted = "--" + self.required[0] if self.required else ""
        problems = path_taking_problems(self.data["with_path"], self.data["without_path"],
                                        self.data["model_state"], wanted)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_refusal_that_swallowed_the_path_turns_it_red_and_names_it(self):
        problems = path_taking_problems(dict(self.data["with_path"], exit_code=0, ok=True),
                                        dict(self.data["without_path"], exit_code=0, refused=False,
                                             refusal=""), self.data["model_state"], "--path")
        self.assertTrue(problems, "'the action ran without a path' stayed green")
        self.assertIn("--path", "\n".join(problems))

    def test_a_session_with_no_model_turns_the_control_arm_red(self):
        problems = path_taking_problems(self.data["with_path"], self.data["without_path"], {}, "--path")
        self.assertTrue(problems, "a session that holds no model stayed green on the control arm")
        self.assertIn("bones", "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
