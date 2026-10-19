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

from test_77_rewind_and_the_layer import (
    CONCRETE_TYPE,
    IMPL_ALLOWED,
    IMPL_HEADER,
    concrete_type_offenders,
    load_pairs,
    patch_pairs,
    source_files,
)
from test_91_console_and_executor import read, set_problems


class PhysicsOffSharesTheSameInterfaceTest(unittest.TestCase):
    def test_the_concrete_stepper_is_named_only_by_its_own_two_files(self):
        rels = source_files(ROOT)
        self.assertGreaterEqual(len(rels), 150,
                                "it only scanned %d src/**/*.{cpp,h} files: the scanner missed a whole directory" % len(rels))
        for rel in IMPL_ALLOWED:
            self.assertIn(rel, rels, "%s is not in the scanned listing" % rel)
        offenders = concrete_type_offenders(load_pairs(ROOT, rels))
        self.assertEqual(offenders, [],
                         "the consumer grew another path to the concrete implementation (physics on/off no longer share one interface):\n"
                         + "\n".join(offenders))
        allowed_text = "".join(text for _rel, text in load_pairs(ROOT, IMPL_ALLOWED))
        self.assertIn(CONCRETE_TYPE, allowed_text)
        self.assertIn(IMPL_HEADER, allowed_text)

    def test_a_downcast_in_a_consumer_is_red(self):
        rels = ("src/bake/bake_operator.cpp",)
        pairs = load_pairs(ROOT, rels)
        self.assertEqual(concrete_type_offenders(pairs), [],
                         "the control group (the untouched file) is already red: this criterion has no discriminating power")
        patched = patch_pairs(pairs, rels[0],
                              "    NullPhysicsStepper null_stepper;",
                              "    if (auto* bullet = dynamic_cast<BulletPhysicsStepper*>(stepper); "
                              "bullet != nullptr) { (void)bullet; }\n"
                              "    NullPhysicsStepper null_stepper;")
        offenders = concrete_type_offenders(patched)
        self.assertTrue(any(o.startswith("src/bake/bake_operator.cpp:") and CONCRETE_TYPE in o
                            for o in offenders),
                        "putting the downcast back into the consumer did not go red: %r" % (offenders,))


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
