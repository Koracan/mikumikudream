#!/usr/bin/env python3
""""只有一处实现"这一族：会话执行器 / 具体步进器各自只许被点名一次，反证撤在那份源码的副本上（这一类从来不起窗口）。

搬自下列窗口侧模块（搬的是位置：类、断言、期望值一个字没动）：
  * tests/test_77_rewind_and_the_layer.py: PhysicsOffSharesTheSameInterface
  * tests/test_91_console_and_executor.py: ThereIsExactlyOneExecutor, TheCounterProof
"""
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
        # 防空洞：那两个文件里必须真的出现，否则「只许它们出现」是空的。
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
    # 控制台、控制端口（将来）与命令行脚本入口**共用一个执行器**：一份实现，不是三条路径。
    #
    # 判的是三样可判的事实：那个执行器的入口在 src/ 下只被**定义**一次；每个调用点都**调到**它；
    # 会话绑定**只有一个入口**（set_session_access）。

    EXECUTOR_DEFINITION = "ScriptReport ScriptInterpreter::run("
    #: 票 11 加进来的第三处调用点：控制端口（跑脚本那一份现在住在 src/control/control_port_dispatch.cpp）调的是**同一个**
    #:   执行器（端口自己新起的只是一份**命名空间**，执行器类型与入口都是那一个）。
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
        """「这个调用点经的是那一个执行器」—— 空列表 = 经了；抽出来好让反证那一族复用。"""
        for name, caller_rel, call in self.CALLERS:
            if caller_rel != rel:
                continue
            return [] if call in body else ["%s (%s) no longer goes through that one executor (looking for %r)" % (name, rel, call)]
        raise AssertionError("no such caller point %r" % rel)

    def test_the_session_binding_has_exactly_one_entry_point(self):
        # 「这一段 Python 看得见哪个会话」只有一个答案：set_session_access 是**唯一**的入口。
        callers = sorted(rel for rel, body in self.source_files()
                        if rel.endswith(".cpp") and "set_session_access(" in body)
        #   票 11 加进来的第四处：控制端口也要把「这一次执行看得见哪个会话」交出去，而它走的
        #   仍然是那**唯一**的入口（set_session_access），不是自己绑一份。
        #   票 06 加进来的第五处：一条**内置脚本**（界面层那一族）也要把"这一段跑在哪个会话上"
        #   交给执行器 —— 它走的同样是那**唯一**的入口，不是自己绑一份、也不是第二种执行器。
        self.assertEqual(callers, ["src/cli/embedded_python.cpp", "src/control/control_port_dispatch.cpp",
                                   "src/gui/console_panel.cpp", "src/gui/session_executor.cpp",
                                   "src/gui/timeline_cli.cpp"],
                         "the places that bind a session are more or fewer than expected (each frontend binds its own => the binding is not the only entry): %s"
                         % callers)

    def test_a_second_executor_definition_would_be_red(self):
        # 反证：把「一份实现」换成「别处也有一份」之后，同一个判定必须点名多出来的那一处。
        defined = [rel for rel, body in self.source_files()
                    if self.EXECUTOR_DEFINITION in body]
        problems = set_problems(defined, defined + ["src/gui/session_executor.cpp"],
                                "the executor implementations (after another one appears elsewhere)")
        self.assertTrue(problems, "after adding a second implementation this criterion is still green => it spins on nothing")
        self.assertIn("src/gui/session_executor.cpp", " ".join(problems))


class TheCounterProofTest(unittest.TestCase):
    # 反证：把执行器换成「只跑无头算子」的旧路径，控制台那几条判定必须红。
    #
    # 这一族在**判据读的那份数据**上做（把调用点换成那个替身），而「控制台真的经那一个执行器」
    # 那几条读的是产品源码与真实行为；两边合起来才说明「换成旧路径 ⇒ 控制台那条判据必须红」。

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
