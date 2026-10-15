#!/usr/bin/env python3
"""端口**跑什么**：算子 / 脚本 / invoke 编辑，以及它只消费的那一个执行器。

拆自 tests/test_92_control_port.py（3891 行）：共用的起跑口、线上声明的形状与共用的读数判词在
tests/control_port_support.py。

判的是**同一条缝只有一份实现**，而不是"两边对齐出来的"：

* 同一个算子、同一组参数：命令行与端口给出的结论与**产物字节**逐字相同；
* 脚本内联与按文件路径两条路：响应逐格相同、会话读数相同；
* 端口的 invoke 也进**同一条**撤销栈：改编辑数据的算子跑完之后深度恰好动一格、同一帧的骨矩阵
  与会话自己的字节都换掉，**一次** undo 就回到原样；不写编辑数据的算子一格都不多；
* 端口只消费票 10 那一个执行器（那一份实现住在 src/cli/embedded_python.cpp），会话绑定只有一个入口。
"""

# WINDOW-MODULE: 本模块起窗口进程（**三**次：算子那一臂、脚本那一臂、invoke 编辑那一臂各一台离屏
#   窗口），所以它在 tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算；那个数由
#   worker 真的数出来（数在 subprocess.Popen 那条缝上），不是按耗时估的。

import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from control_port_support import (
    BONE,
    EXECUTOR_BINDING,
    EXECUTOR_CALL,
    EXECUTOR_TYPE,
    MODEL,
    MOTION,
    OPEN_THE_FIXTURE,
    WIDGET_OP,
    Port,
    fold,
    operator_declarations,
    run_cli,
    setUpModule,              # noqa: F401 —— 一处实现（support 里那一份）
    sha256_file,
)


# ============================ 跑算子：与命令行同结论同字节 ============================


class TheOperatorAgreesWithTheCommandLineTest(unittest.TestCase):
    # 同一个算子、同一组参数：命令行与端口给出的**结论**与**产物字节**逐字相同。
    #
    # 两条路走的是同一个 call_operator()（同一份参数表、同一句点名、同一个退出码映射），
    # 所以这不是「两边对齐出来的」，而是结构上只有一份实现。

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="operator")
        cls.product = os.path.join(cls.port.data, "product.vmd")
        cls.params = {"model": MODEL, "motion": MOTION, "bone": BONE, "frame": "7",
                      "translation": "1,2,3", "rotation": "0,0,0,1", "output": cls.product}
        cls.cli = run_cli("motion_set_key",
                          *sum([["--" + k, v] for k, v in cls.params.items()], []))
        cls.cli_bytes = sha256_file(cls.product) if os.path.isfile(cls.product) else None
        if os.path.isfile(cls.product):
            os.remove(cls.product)
        cls.response = cls.port.ask_json({"op": "run_operator", "operator": "motion_set_key",
                                          "params": cls.params})
        cls.port_bytes = sha256_file(cls.product) if os.path.isfile(cls.product) else None

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def cli_lines(self):
        return [line for line in (self.cli.stdout or "").splitlines() if line.strip()]

    def port_lines(self):
        return [line for line in (self.response["text"] or "").splitlines() if line.strip()]

    def test_both_front_ends_ran_and_judged_the_same_thing(self):
        self.assertEqual(self.cli.returncode, 0, "the command line side did not run: %s" % fold(self.cli.stdout))
        self.assertEqual(self.response["exit_code"], 0,
                         "the exit code the port side gave is not the judged-yes one: %s" % self.response["refusal"])
        self.assertFalse(self.response["refused"], "the port side refused this one: %s"
                         % self.response["refusal"])

    def test_the_verdict_lines_are_word_for_word_the_same(self):
        self.assertTrue(self.cli_lines(), "the command line side printed not a single character: %s" % self.cli.stdout)
        self.assertEqual(self.cli_lines(), self.port_lines(),
                         "the two front ends do not give the verbatim identical verdict for the same argument combination")

    def test_the_product_bytes_are_the_same_bytes(self):
        self.assertIsNotNone(self.cli_bytes, "the command line side produced no product: %s" % fold(self.cli.stdout))
        self.assertIsNotNone(self.port_bytes, "the port side produced no product: %s"
                             % fold(self.response["text"]))
        self.assertEqual(self.cli_bytes, self.port_bytes,
                         "the two front ends produce different bytes for the same argument combination")

    def test_one_flipped_byte_in_the_product_is_red_and_names_the_hash(self):
        #   反证：把产物换成一个只差一个字节的样本之后，逐字节那条必须红并点名那个 sha256。
        other = self.cli_bytes[:-1] + ("0" if self.cli_bytes[-1] != "0" else "1")
        problems = [] if other == self.cli_bytes else ["the product bytes differ: %s vs %s"
                                                        % (self.cli_bytes, other)]
        self.assertTrue(problems, "after swapping one byte the byte-for-byte criterion is still green => it spins on nothing")
        self.assertIn(self.cli_bytes, problems[0])


# ============================ 跑脚本：内联与路径两条路 ============================


class TheScriptRunsInlineAndByPathTest(unittest.TestCase):
    # 内联代码与文件路径两种形态都能跑，而且两条路的**响应逐格相同**。

    CODE = "import mmdm\nmmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('state')['data']" % MODEL

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="script")
        cls.path = os.path.join(cls.port.data, "open-the-model.py")
        with open(cls.path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(cls.CODE)
        cls.inline = cls.port.ask_json({"op": "run_script", "script": cls.CODE})
        cls.by_path = cls.port.ask_json({"op": "run_script", "script_path": cls.path})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def judged_fields(self):
        return ("op", "exit_code", "refused", "refusal", "traceback", "text")

    def test_the_inline_form_really_opened_the_session(self):
        self.assertEqual(self.inline["exit_code"], 0,
                         "the inline-code run is not the judged-yes one: %s" % self.inline["refusal"])
        self.assertTrue(self.inline["state"]["has_model"],
                        "the inline code did not really open the session (did it run a different path?): %s"
                        % fold(self.inline["state"].get("model_path", "")))

    def test_both_forms_agree_field_by_field(self):
        for field in self.judged_fields():
            with self.subTest(field=field):
                self.assertEqual(self.inline[field], self.by_path[field],
                                 "the inline path and the file path do not give the same answer on %r" % field)

    def test_both_forms_left_the_same_session_state(self):
        for field in ("has_model", "model_path", "frame", "bones"):
            with self.subTest(field=field):
                self.assertEqual(self.inline["state"][field], self.by_path["state"][field],
                                 "the session readings after the two paths differ on %r" % field)

    def test_a_response_from_a_third_route_is_red(self):
        #   反证：造一份「第二条路说了一句别的」⇒ 逐格那条必须红并点名是哪一格。
        other = dict(self.by_path)
        other["exit_code"] = 1
        problems = [field for field in self.judged_fields()
                    if self.inline[field] != other[field]]
        self.assertTrue(problems, "two different responses were judged identical => it spins on nothing")
        self.assertIn("exit_code", problems)

    def test_a_script_path_that_does_not_exist_is_refused_by_name(self):
        response = self.port.ask_json({"op": "run_script",
                                       "script_path": os.path.join(self.port.data, "no-such.py")})
        self.assertTrue(response["refused"], "a script path that cannot be read is not a refusal: %s" % response["text"])
        self.assertEqual(response["exit_code"], 2, "the refusal must go through the one exit code map: %s"
                         % response["refusal"])
        self.assertIn("no-such.py", response["refusal"],
                      "the refusal does not name what was missing: %s" % response["refusal"])

    def test_the_port_captures_what_the_script_prints_and_restores_the_standard_output(self):
        # 一次执行把标准输出换成「写穿 + 记账」的那一个：控制端口的这一格里读得到 print（票 08 的
        # 第一格），而一次执行结束后 sys.stdout 必须还是原来那一个（下一段代码不许还挂在这一份上）。
        marker = os.path.join(self.port.data, "stdout-restored.txt")
        if os.path.isfile(marker):
            os.remove(marker)
        code = ("import sys, io\n"
                "before, out = repr(sys.stdout), io.open(%r, %r, encoding=%r)\n"
                "print(%r)\n"
                "out.write(str(repr(sys.stdout) == before) + chr(10))\n"
                "out.write(str(repr(type(sys.__stdout__).__name__).find(%r) < 0) + chr(10))\n"
                "out.close()\n" % (marker, "w", "utf-8", "the-port-reads-what-the-script-printed",
                                   "ScriptStdout"))
        printed = "the-port-reads-what-the-script-printed"
        response = self.port.ask_json({"op": "run_script", "script": code})
        self.assertEqual(response["exit_code"], 0,
                         "the port did not run that script: %s" % fold(response["refusal"] or response["text"]))
        self.assertIn(printed, response["text"],
                      "the port's text cell is empty of what the script printed: %r" % response["text"])
        # 写穿那一条：这一跑**真的**标准输出上也有它（判据读的是窗口进程自己写的那一行）。
        self.assertIn(printed, "\n".join(self.port.lines),
                      "the bytes print() wrote did not reach the real standard output of this window: %s"
                      % fold("\n".join(self.port.lines)))
        self.assertTrue(os.path.isfile(marker), "the script never reached its own marker file")
        with open(marker, encoding="utf-8") as handle:
            restored = handle.read()
        self.assertIn("True", restored,
                      "the standard output was not put back after that execution: %s" % restored)

    def test_the_port_still_separates_a_crash_and_now_the_text_is_what_was_printed(self):
        # 三格各管各的（一条规则，没有分支）：拒绝句在 refusal、印出来的东西在 text、崩溃的
        # traceback 在 traceback。所以一次崩掉的运行里，text 只有「崩之前印的那些」。
        printed = "printed-before-the-crash-on-the-port"
        response = self.port.ask_json({"op": "run_script",
                                       "script": "print(%r)\nraise ValueError(%r)\n"
                                                 % (printed, "boom")})
        self.assertEqual(response["exit_code"], 1,
                         "a script that raised of its own accord is a judged-no run: %s"
                         % fold(response["refusal"]))
        self.assertFalse(response["refused"], "the script crashed, it was not refused: %s"
                         % fold(response["refusal"]))
        # 那一格的意思是「这条判定是『是』」，不是「没被拒」：判定否的一条运行必须读到 ok=false。
        self.assertIs(response["ok"], False,
                      "a judged-no run has to read ok=false (that cell means 'this verdict is yes'): %r"
                      % response["ok"])
        self.assertIn("ValueError", response["traceback"],
                      "the traceback cell does not carry the crash: %s" % fold(response["traceback"]))
        self.assertIn(printed, response["text"],
                      "the text cell lost what the script printed before it crashed: %r" % response["text"])
        self.assertNotIn("ValueError", response["text"],
                         "the traceback is in the text cell although that cell is what was PRINTED: %r"
                         % response["text"])


# ================== 端口的 invoke：改了编辑数据就要进那一条撤销栈 ==================


#: 编辑那一步进没进撤销栈：深度必须动了**恰好一格**，游标跟着走到栈顶。
def edit_step_problems(load_state, edit_state):
    problems = []
    before = load_state.get("undo_depth")
    after = edit_state.get("undo_depth")
    if after != before + 1:
        problems.append("the undo depth did not move by one step after the edit (depth %s -> %s)"
                        % (before, after))
    if edit_state.get("undo_cursor") != after:
        problems.append("the undo cursor is not at the top after the edit (cursor %s, depth %s)"
                        % (edit_state.get("undo_cursor"), after))
    return problems


#: 编辑看得见吗：同一帧的骨矩阵与会话自己的字节**都**必须换掉。
def edit_visibility_problems(before_bones, after_bones, before_project, after_project):
    problems = []
    if after_bones == before_bones:
        problems.append("the bones of the edited frame are byte for byte the ones from before the edit => the "
                        "session was not re-evaluated after the edit (the frame cache and the world are what an "
                        "edit invalidates)")
    if after_project == before_project:
        problems.append("the session's own bytes are unchanged => the edit never reached the session")
    return problems


class ThePortsInvokeEditLandsOnTheOneUndoStackTest(unittest.TestCase):
    """端口那条 invoke 路直接调算子，所以「一步编辑 = 一步撤销」与「编辑看得见」都得它自己做完。

    窗口那几条编辑路走 GizmoSession：它在 seam 之前开一个事务（撤销栈只在 begin/end_gesture 之间收
    delta，事务外的 delta 会被记成 dangling 并在下一次 begin 时丢掉），seam 之后再调一次
    TimelineSession::refresh_after_edit()（活范围重算 + 帧缓存与世界作废）并求值那一帧。
    端口这条路上没有 GizmoSession，所以缺哪一步这里就判哪一步：

    * 深度：跑完之后会话自己的 undo_depth 从 0 到 1（不是"以为改了"），而且**一次** undo 就回到原样；
    * 看得见：同一帧的骨矩阵在编辑之后不再逐字节相同（帧缓存与世界作废过才会变），一次 undo 之后
      又逐字节相同；
    * 反方向：**不**改编辑数据的算子跑一趟（rc=0，真的跑了），撤销栈上一格都不多。

    「谁改编辑数据」从注册表的报告里读，判据里没有第二份名单；驱动用的实参是本判据自己的事。
    """

    #: 改编辑数据的那一个（它的声明由第一条判据从报告里核）。
    EDIT_OPERATOR = "motion_set_key"
    #: 不写编辑数据的那一个（同一条判据核它的声明）。
    READ_ONLY_OPERATOR = "inspect"
    #: 编辑落在第 0 根骨（全ての親）：它不是物理驱动的那一根，所以这一改真的会动骨矩阵。
    EDIT_BONE = "\u5168\u3066\u306e\u89aa"
    EDIT_FRAME = 0

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="invoke-undo")
        cls.declarations = operator_declarations()
        cls.load = cls.port.ask_json({"op": "run_script", "script": OPEN_THE_FIXTURE})
        cls.before_project = cls.project_bytes("before")
        cls.before_bones = cls.bones_bytes("before")
        #   ① 反方向：一个**不**改编辑数据的算子，它跑过之后撤销栈上一格都不许有。
        cls.read_only = cls.port.ask_json(cls.read_only_request())
        #   会话读数改从一条**普通的**（窗口线程答的）请求读：status 现在是控制类，它一格会话读数
        #   都不带。
        cls.after_read_only = cls.port.ask_json({"op": WIDGET_OP})
        cls.undo_with_nothing_to_undo = cls.undo_and_state()
        #   ② 改编辑数据的那一个：一条请求 = 一步撤销，而且这一步看得见。
        cls.edit = cls.port.ask_json(cls.edit_request())
        cls.after_edit_project = cls.project_bytes("after-edit")
        cls.after_edit_bones = cls.bones_bytes("after-edit")
        #   ③ 一次 undo：它必须把会话带回原样。
        cls.undo = cls.undo_and_state()
        cls.after_undo_project = cls.project_bytes("after-undo")
        cls.after_undo_bones = cls.bones_bytes("after-undo")
        #   ④ 反方向（第二趟）：栈里还留着一格（游标 0）时再跑一个不写编辑数据的算子 ⇒ 深度不动。
        cls.read_only_again = cls.port.ask_json(cls.read_only_request())
        cls.after_read_only_again = cls.port.ask_json({"op": WIDGET_OP})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    # ---- 请求那几格 ----
    @classmethod
    def edit_request(cls, bone=None, frame=None):
        return {"op": "run_operator", "operator": cls.EDIT_OPERATOR, "context": "invoke",
                "params": {"bone": cls.EDIT_BONE if bone is None else bone,
                           "frame": str(cls.EDIT_FRAME if frame is None else frame),
                           "translation": "1,2,3"}}

    @classmethod
    def read_only_request(cls):
        #   它没有交互入口，所以端口这条路上跑的是**无头**那一条（声明里也说了它不需要上下文）。
        return {"op": "run_operator", "operator": cls.READ_ONLY_OPERATOR, "context": "execute",
                "params": {"model": MODEL, "motion": MOTION}}

    @classmethod
    def undo_and_state(cls):
        return cls.port.ask_json({"op": "run_script",
                                  "script": "import mmdm\nmmdm.invoke_operator('undo')['data']\nmmdm.invoke_operator('state')['data']"})

    # ---- 会话自己的两份读数 ----
    @classmethod
    def project_bytes(cls, tag):
        """会话自己的字节：把会话存成工程文件，读它的 sha256（编辑真的进了会话才有新字节）。"""
        path = os.path.join(cls.port.data, "invoke-undo-%s.mmdm" % tag)
        response = cls.port.ask_json({"op": "run_script",
                                      "script": "import mmdm\nmmdm.invoke_operator('save_project', path=%r)['data']" % path})
        assert response["exit_code"] == 0, "saving the session failed: %s" % fold(response["text"])
        return sha256_file(path)

    @classmethod
    def bones_bytes(cls, tag):
        """同一帧的骨矩阵（这份 dump 只写**当前帧**）：编辑之后必须变，undo 之后必须逐字节回到原样。"""
        path = os.path.join(cls.port.data, "invoke-undo-%s.jsonl" % tag)
        response = cls.port.ask_json({"op": "run_script",
                                      "script": "import mmdm\nmmdm.invoke_operator('dump_bones', output=%r)['data']" % path})
        assert response["exit_code"] == 0, "dumping the bones failed: %s" % fold(response["text"])
        return sha256_file(path)

    # ---- 判据 ----
    def test_the_two_operators_are_declared_the_way_this_criterion_needs(self):
        writing = self.declarations[self.EDIT_OPERATOR]
        reading = self.declarations[self.READ_ONLY_OPERATOR]
        self.assertTrue(writing["writes_edit_data"],
                        "%s is not declared as writing edit data => this criterion drives the wrong operator: %s"
                        % (self.EDIT_OPERATOR, fold(json.dumps(writing, ensure_ascii=False))))
        self.assertIn("session", writing["context_requirements"],
                      "%s does not declare that it needs the session => the invoke context is the wrong one: %s"
                      % (self.EDIT_OPERATOR, fold(json.dumps(writing, ensure_ascii=False))))
        self.assertFalse(reading["writes_edit_data"],
                         "%s is declared as writing edit data => it cannot stand for the read-only arm: %s"
                         % (self.READ_ONLY_OPERATOR, fold(json.dumps(reading, ensure_ascii=False))))

    def test_the_edit_really_ran(self):
        self.assertEqual(self.edit["exit_code"], 0,
                         "the edit did not run: %s" % fold(self.edit.get("refusal") or self.edit["text"]))
        self.assertFalse(self.edit["refused"], "the edit was refused: %s" % fold(self.edit["refusal"]))
        self.assertNotEqual(self.edit["state"].get("undo_depth"), None,
                            "the invoke answer carries no session readings to judge the stack with")

    def test_the_edit_landed_as_exactly_one_undo_step(self):
        problems = edit_step_problems(self.load["state"], self.edit["state"])
        self.assertFalse(problems, "\n".join(problems))

    def test_the_live_session_sees_the_edit(self):
        problems = edit_visibility_problems(self.before_bones, self.after_edit_bones,
                                            self.before_project, self.after_edit_project)
        self.assertFalse(problems, "\n".join(problems))

    def test_one_undo_brings_the_original_state_back(self):
        self.assertEqual(self.undo["exit_code"], 0, "the undo did not run: %s" % fold(self.undo["text"]))
        self.assertFalse(self.undo["refused"], "the undo was refused: %s" % fold(self.undo["refusal"]))
        state = self.undo["state"]
        self.assertEqual((state["undo_depth"], state["undo_cursor"]), (1, 0),
                         "one undo did not spend exactly the step the edit left behind: %s"
                         % fold(json.dumps(state, ensure_ascii=False)))
        self.assertEqual(self.after_undo_bones, self.before_bones,
                         "one undo did not bring the bones of that frame back byte for byte")
        self.assertEqual(self.after_undo_project, self.before_project,
                         "one undo did not bring the session's own bytes back")

    def test_an_operator_that_writes_no_edit_data_adds_no_history_entry(self):
        self.assertEqual(self.read_only["exit_code"], 0,
                         "%s did not run, so this arm proves nothing: %s"
                         % (self.READ_ONLY_OPERATOR, fold(self.read_only["text"])))
        self.assertFalse(self.read_only["refused"], "the read-only operator was refused: %s"
                         % fold(self.read_only["refusal"]))
        self.assertEqual((self.after_read_only["state"]["undo_depth"],
                          self.after_read_only["state"]["undo_cursor"]), (0, 0),
                         "an operator that writes no edit data left something on the undo stack")
        self.assertTrue(self.undo_with_nothing_to_undo["refused"],
                        "after a run that wrote nothing there was still something to undo: %s"
                        % fold(self.undo_with_nothing_to_undo["text"]))
        #   第二趟：栈里留着一格（游标 0）时再跑 ⇒ 深度不动（多一格就是空事务进了历史）。
        self.assertEqual(self.after_read_only_again["state"]["undo_depth"],
                         self.undo["state"]["undo_depth"],
                         "a second run that writes no edit data pushed another entry on the undo stack")
        self.assertEqual(self.after_read_only_again["state"]["undo_cursor"], 0,
                         "the cursor moved although nothing was written")

    # ---- 反证 ----
    def test_an_edit_that_left_no_undo_step_is_red(self):
        problems = edit_step_problems(self.load["state"], self.load["state"])
        self.assertTrue(problems, "an edit that left no undo step is still green => that criterion spins on nothing")

    def test_an_edit_that_changed_nothing_visible_is_red(self):
        problems = edit_visibility_problems(self.before_bones, self.before_bones,
                                            self.before_project, self.before_project)
        self.assertTrue(problems, "an edit that changed nothing visible is still green => that criterion spins "
                                  "on nothing")
        self.assertEqual(len(problems), 2, "both halves must speak: %s" % problems)


# ============================ 一个执行器 ============================


class ThePortUsesTheOneExecutorTest(unittest.TestCase):
    # 端口**只消费**票 10 那一个执行器：执行器只有一份实现，端口与控制台、脚本入口都调到它，
    # 会话绑定只有一个入口。

    EXECUTOR_DEFINITION = "ScriptReport ScriptInterpreter::run("

    def source_files(self):
        out = []
        for dirpath, _dirnames, filenames in os.walk(os.path.join(ROOT, "src")):
            for name in sorted(filenames):
                if name.endswith((".cpp", ".h")):
                    path = os.path.join(dirpath, name)
                    with open(path, encoding="utf-8") as handle:
                        out.append((os.path.relpath(path, ROOT).replace("\\", "/"), handle.read()))
        return out

    def test_the_executor_still_has_exactly_one_implementation(self):
        defined = sorted(rel for rel, body in self.source_files()
                         if self.EXECUTOR_DEFINITION in body)
        self.assertEqual(defined, ["src/cli/embedded_python.cpp"],
                         "that executor has %d implementations (one implementation, not three paths): %s"
                         % (len(defined), defined))

    def test_the_port_reaches_that_executor_and_binds_the_session_through_it(self):
        sources = dict(self.source_files())
        body = sources.get("src/control/control_port_dispatch.cpp", "")
        self.assertIn(EXECUTOR_TYPE, body,
                      "the port does not use that one executor type (did it grow an execution path of its own?)")
        self.assertIn(EXECUTOR_CALL, body,
                      "the port does not reach that one executor (did it grow an execution path of its own?)")
        self.assertIn(EXECUTOR_BINDING, body,
                      "the port does not bind the session through that one entry point: %s" % fold(body[:200]))

    def test_the_port_does_not_build_its_own_interpreter_besides_the_executor_one(self):
        #   「端口每一次请求新建一份命名空间」是用**同一个**执行器对象新建的，不是另一份实现。
        sources = dict(self.source_files())
        body = sources["src/control/control_port_dispatch.cpp"]
        made = re.findall(r"new " + re.escape(EXECUTOR_TYPE) + r"\(\)", body)
        self.assertTrue(made,
                        "the namespace arm of the port is gone: %s" % fold(body[-2000:]))
        #   命名空间策略就是两档：每次新建一份（默认）与「复用这一份」。所以构造点**恰好两个**，
        #   而执行只有**一个**调用点 —— 多一个构造点就是第三档命名空间，少一个就是某档没了。
        self.assertEqual(len(made), 2,
                         "the port constructs that executor in %d places (the namespace has only two arms, fresh / reuse): %s"
                         % (len(made), fold(body[-2000:])))
        self.assertEqual(body.count(EXECUTOR_CALL), 1,
                         "more than one place executes the port code (so there is more than one execution path)")

    def test_swapping_the_executor_for_a_headless_path_is_red(self):
        #   反证：把端口那一处调用换成「只跑无头算子」的旧路径 ⇒ 那两条必须红。
        sources = dict(self.source_files())
        original = sources["src/control/control_port_dispatch.cpp"]
        swapped = original.replace(EXECUTOR_CALL, "run_headless_operators_only(")
        self.assertNotEqual(swapped, original, "this sample shows no change => the counter-evidence spins on nothing")
        problems = []
        if EXECUTOR_CALL not in swapped:
            problems.append("the port no longer goes through that one executor (it was swapped for the old "
                            "headless-operators-only path)")
        self.assertTrue(problems, "after switching to the old path that criterion is still green => it spins on nothing")
