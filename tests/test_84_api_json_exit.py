#!/usr/bin/env python3
"""那个机读出口自己：版本、ways 格那一栏的缺席、模块的入口清单，以及退出码那张表的定义。

原来这里还判：文档里没有会话那一节、文档与出口仍然对账、以及"文档里又长出那一节就红"。
那三条判的是那份副本怎么写（它已经有它自己的三件事实，见 test_84b_packaged_api_doc），
删掉它们以后这一份只判出口自己。重新立的条件：有人发现文档与出口不再从同一处来。

票 03：旧 schema 号 mmdm.api/10 不再出现在字节里那一条已删；现在只判本版 schema 是
mmdm.api/26（票 04 随"第二个模块块消失"、上一次随"算子行少了答案那一格"、再上一次随"写面那一格多了
编辑史那一个名字"各换一版；这一次随"状态答案不再答'算了几份'那一格"再换一版），以及每一格的两向对账。
重新立旧号缺席的判据：
产品把"支持的版本集合"报成读数。
削过（票 12）：删掉的是 --version 与版本格的两源对账、六条短的帮助读法反证、可见性过滤反证、会话块「已删」那一族、四条出口码反证与帮助页渲染那张表（文档那一半归票 04），以及只判「它跑了」的前提。重新立：某件事实答不出「什么改动是对的而它仍然绿」。

票 14（文本 / i18n）：删了四处报告措辞（三处 does not render、一处 stops in the middle of a pair）；
报告仍按标记、算子名、字符数与缺的那一行判。重新立的条件：这份报告成为产品读数而不是器械自述。

票 11：命令行不再列算子、也不再有一条算子的帮助页，所以「帮助页上的算子名单与参数表」那一族
（含它那一套短读法的反证）整族退场：它判的是那两页，那两页不存在了。四个退出码仍然逐一取到，
只是 0 那一格现在是 --version 而不是一条算子。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import hashing       # noqa: E402

from api_json_support import (API_SCHEMA,
                          EXIT_CODE_IDENTITIES,
                          EXIT_CODES_HEADING,
                          TMP,
                          api_exit,
                          exit_code_agreement_problems,
                          exit_code_identity_problems,
                          help_exit_code_rows,
                          run_mmdm,
                          text_of,
                          ways_cell_problems,
                          WAYS_KEY)


class TheExitItselfTest(unittest.TestCase):

    def test_it_exits_zero_and_prints_one_json_object(self):
        proc = run_mmdm("--api-json")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["schema"], API_SCHEMA,
                         "the exit reports the schema %r, this version promises %r"
                         % (payload.get("schema"), API_SCHEMA))
        self.assertTrue(payload["version"], "the exit has to report the version (it is the one and only version literal of the document)")

    def test_two_runs_are_byte_identical(self):
        first = run_mmdm("--api-json").stdout.encode("utf-8")
        second = run_mmdm("--api-json").stdout.encode("utf-8")
        self.assertEqual(hashing.sha256_bytes(first), hashing.sha256_bytes(second),
                         "two runs of the exit from the same build produce different bytes => the packaged document cannot be byte-for-byte reproducible")

    def test_an_extra_argument_is_refused_and_nothing_is_printed(self):
        proc = run_mmdm("--api-json", "junk")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("takes no arguments", text_of(proc))
        self.assertEqual(proc.stdout, "", "a refusal = nothing was done: stdout must not hold half a JSON\n%s" % proc.stdout)


class NoOperatorReportsAWayTest(unittest.TestCase):
    """这一版一条名字只有一种实现：出口里没有再报「它是哪一半」的那一栏，参数行里也没有。"""

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()

    def test_no_operator_and_no_parameter_carries_a_ways_cell(self):
        problems = ways_cell_problems(self.payload)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_criterion_reads_every_entry_of_the_exit(self):
        entries = self.payload.get("operators") or []
        self.assertGreaterEqual(len(entries), 2,
                                "the exit reports %d operator(s): a criterion about a cell that is absent from"
                                " every row judges almost nothing" % len(entries))
        self.assertNotIn('"%s"' % WAYS_KEY, json.dumps(entries),
                         "the operator face still holds a %r key somewhere, although this version has no such"
                         " cell: %s" % (WAYS_KEY, json.dumps(entries)[:600]))


class TheModuleHasOneSessionSideEntryTest(unittest.TestCase):
    """脚本那一面只剩一条入口：那个模块里没有第二条「没有会话也能跑」的路。"""

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()

    def test_the_module_declares_exactly_the_one_entry(self):
        block = self.payload.get("python_module") or {}
        entries = [str(entry.get("name")) for entry in block.get("entries") or []]
        self.assertEqual(entries, ["invoke_operator"],
                         "the module declares %r: this version has one session-side entry and no second way"
                         " that runs without a session" % (entries,))
        self.assertTrue(all(entry.get("needs_context") for entry in block.get("entries") or []),
                        "the one entry has to say it needs the session it runs on: %s"
                        % json.dumps(block.get("entries"))[:600])


class TheFourExitCodesAreReachableTest(unittest.TestCase):

    def test_all_four_exit_codes_are_reachable_on_this_front_end(self):
        judged_yes = run_mmdm("--version")
        self.assertEqual(judged_yes.returncode, 0, text_of(judged_yes))
        refused = run_mmdm("no_such_operator_at_all")
        self.assertEqual(refused.returncode, 2, text_of(refused))
        no_entry = run_mmdm("select_model")
        self.assertEqual(no_entry.returncode, 3,
                         "naming an operator is 'this name is not a command' => 3:\n%s" % text_of(no_entry))
        os.makedirs(TMP, exist_ok=True)
        script = os.path.join(TMP, "crash.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("raise ValueError(%r)\n" % "boom")
        crashed = run_mmdm("python", script)
        self.assertEqual(crashed.returncode, 1, "the script crashing on its own is 1:\n%s" % text_of(crashed))


class TheExitCodesHaveOneDefinitionTest(unittest.TestCase):

    # 「退出码只有一处定义」这件事由两样东西守着，两样都不读源码文本：产品自报的那张表（四个身份名、
    # 四个数、四句人话；机读出口与帮助页各渲染一次，两处两向对账），以及类型 —— 前端每一条返回路径都
    # 回 ExitCode，那个类型里只有这四个值，所以一个手写的 return 2; 编译不过（那是编译器的事，这条
    # 判据不把它再说一遍）。

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.payload = api_exit()
        cls.help = run_mmdm("--help")
        cls.reported = dict((str(row.get("name")), (row.get("code"), row.get("meaning")))
                            for row in cls.payload.get("exit_codes") or [])
        cls.helped, cls.unreadable = help_exit_code_rows(cls.help.stdout)
        print("[T84-codes] the exit reports %r; the help page renders %r; the identities this criterion"
              " expects) are %r"
              % (sorted(cls.reported),
                 "(no %s section)" % EXIT_CODES_HEADING if cls.helped is None else sorted(cls.helped),
                 [name for name, _code in EXIT_CODE_IDENTITIES]))

    def test_the_exit_reports_the_four_codes_with_their_names_their_numbers_and_their_meanings(self):
        problems = exit_code_identity_problems(self.payload.get("exit_codes"), "mmdm --api-json")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_help_page_renders_that_same_table(self):
        self.assertEqual(self.unreadable, [],
                         "a line in the %r section of the help page cannot be read as a row (this exit"
                         " reports %r): %r" % (EXIT_CODES_HEADING, sorted(self.reported), self.unreadable))
        self.assertIsNotNone(self.helped,
                             "the help page renders no %r section although the exit reports %r"
                             % (EXIT_CODES_HEADING, sorted(self.reported)))
        problems = exit_code_agreement_problems(self.reported, self.helped)
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
