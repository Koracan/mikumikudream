#!/usr/bin/env python3
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root

from test_91_console_and_executor import read, set_problems

# 删掉的一族判据（PhysicsOffSharesTheSameInterfaceTest）：原来它读 src/ 下的文本，判「具体那个物理步进类型
# 只被它自己那两份文件点名、consumer 里没有向下转型」。它判不了什么：某个类型名出现在哪份文件里是源码文本
# 的形状，判据不许读源码（ADR-0045）。它原来拦的那件事——物理开与关走了两条路径——归票 10 那一族，那边已
# 改判链接集合（被链进来的库与导入表），不再靠读源码。


class ThereIsExactlyOneExecutorTest(unittest.TestCase):

    EXECUTOR_DEFINITION = "ScriptReport ScriptInterpreter::run("
    CALLERS = (("console", os.path.join("src", "gui", "console_panel.cpp"), "interpreter_.run("),
               ("script_entry", os.path.join("src", "gui", "timeline_cli.cpp"), "interpreter.run("),
               ("control_port", os.path.join("src", "control", "control_port_dispatch.cpp"), "runner.run(code)"))

    def source_files(self):
        out = []
        for dirpath, _dirnames, filenames in os.walk(os.path.join(ROOT, "src")):
            for name in sorted(filenames):
                if name.endswith((".cpp", ".h")):
                    path = os.path.join(dirpath, name)
                    out.append((os.path.relpath(path, ROOT).replace(chr(92), "/"), read(path)))
        return out

    def test_the_executor_has_exactly_one_implementation(self):
        defined = sorted(rel for rel, body in self.source_files()
                         if self.EXECUTOR_DEFINITION in body)
        self.assertEqual(defined, ["src/cli/embedded_python.cpp"],
                         "that executor has %d implementations (one implementation, not three paths): %s"
                         % (len(defined), defined))

    def test_every_caller_reaches_that_one_executor(self):
        for name, rel, call in self.CALLERS:
            with self.subTest(caller=name):
                body = read(os.path.join(ROOT, rel))
                self.assertEqual(self.executor_call_problems(rel, body), [],
                                 "%s no longer goes through that one executor" % name)

    def executor_call_problems(self, rel, body):
        for name, caller_rel, call in self.CALLERS:
            if caller_rel != rel:
                continue
            return [] if call in body else ["%s (%s) no longer goes through that one executor (looking for %r)" % (name, rel, call)]
        raise AssertionError("no such caller point %r" % rel)

    def test_the_session_binding_has_exactly_one_entry_point(self):
        callers = sorted(rel for rel, body in self.source_files()
                        if rel.endswith(".cpp") and "set_session_access(" in body)
        self.assertEqual(callers, ["src/cli/embedded_python.cpp", "src/control/control_port_dispatch.cpp",
                                   "src/gui/console_panel.cpp", "src/gui/session_executor.cpp",
                                   "src/gui/timeline_cli.cpp"],
                         "the places that bind a session are more or fewer than expected (each frontend binds its own => the binding is not the only entry): %s"
                         % callers)

    def test_a_second_executor_definition_would_be_red(self):
        defined = [rel for rel, body in self.source_files()
                    if self.EXECUTOR_DEFINITION in body]
        problems = set_problems(defined, defined + ["src/gui/session_executor.cpp"],
                                "the executor implementations (after another one appears elsewhere)")
        self.assertTrue(problems, "after adding a second implementation this criterion is still green => it spins on nothing")
        self.assertIn("src/gui/session_executor.cpp", " ".join(problems))


class TheCounterProofTest(unittest.TestCase):

    HEADLESS_PATH = "run_headless_operators_only("

    def swapped(self, rel, call):
        body = read(os.path.join(ROOT, rel))
        return body, body.replace(call, self.HEADLESS_PATH)

    def test_swapping_the_console_caller_breaks_the_sharing_criterion(self):
        name, rel, call = ThereIsExactlyOneExecutorTest.CALLERS[0]
        body, swapped = self.swapped(rel, call)
        self.assertNotEqual(swapped, body, "this sample shows no change => the counter-evidence spins on nothing")
        problems = ThereIsExactlyOneExecutorTest().executor_call_problems(rel, swapped)
        self.assertTrue(problems,
                        "after swapping %s for the old headless-operators-only path that criterion is still green => it spins on nothing: %s"
                        % (name, problems))

    def test_swapping_the_script_entry_breaks_the_sharing_criterion(self):
        name, rel, call = ThereIsExactlyOneExecutorTest.CALLERS[1]
        body, swapped = self.swapped(rel, call)
        self.assertNotEqual(swapped, body, "this sample shows no change => the counter-evidence spins on nothing")
        problems = ThereIsExactlyOneExecutorTest().executor_call_problems(rel, swapped)
        self.assertTrue(problems,
                        "after swapping %s for the old headless-operators-only path that criterion is still green => it spins on nothing: %s"
                        % (name, problems))
