#!/usr/bin/env python3
"""机读的那一份出口（`mmdm --api-json`）**本身**：只读、集合两向、退出码只有一个定义。

拆自原来那一份 tests/test_84_api_json_exit.py（2009 行）：其余几族各自成模块，共用的起跑口与
共用常量在 tests/api_json_support.py。这一份判的是：
* **只读**：跑它不执行任何算子、不在磁盘上留任何文件（与 --version / --python-info 同族），
  多给一个参数按「拒绝」处理（退出码 2，stdout 一个字节都不许有）；
* **名字集合 / 逐算子参数集合 / 可见性 / 是否需要执行上下文**：出口报的集合与**另一份读数**
  （`mmdm --help`、注册表单测二进制）逐个双向对账；
* **退出码**：四个码各出现一次，且走注册表那**一份**定义（TheExitCodesHaveOneDefinitionTest）；
* **那一族（`mmdm.session.*`）不在**：顶层键里没有它、整份文本里也没有那一行，那份文档里也
  没有那一组（票 08 删掉了那一层）；反证留着：塞回去必须红并点名它。
"""
import ast
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import api_doc       # noqa: E402
import control_port_doc   # noqa: E402
import portable_common as common   # noqa: E402
import prose_forms   # noqa: E402
import skill_doc     # noqa: E402
import hashing       # noqa: E402

# 判据自己那两条共用读法（帮助的入口清单与逐算子参数表）：从既有模块借，**不抄一份**。
from test_27_invalid_params_exit_code import global_help_operators  # noqa: E402
from test_27_invalid_params_exit_code import help_param_table  # noqa: E402
from test_83_operator_declarations import run_unit  # noqa: E402

import tmp_root

from api_json_support import (API_SCHEMA,
                          DELETED_DOC_GROUP,
                          DELETED_DOC_ROW,
                          DELETED_EXIT_KEY,
                          EXIT_CODES,
                          ROOT,
                          TMP,
                          UNIT_CODES_LINE,
                          UNIT_DECL_MARKERS,
                          api_exit,
                          empty_cwd,
                          run_mmdm,
                          text_of)

def payload_operators(payload, visible=None):
    operators = payload.get("operators") or []
    if visible is None:
        return operators
    return [entry for entry in operators if bool(entry.get("visible")) is visible]


def names_of(operators):
    return sorted(entry["name"] for entry in operators)


def set_problems(label, left, right, why):
    """两个集合的**双向**差集（空 = 一致）；每一条都点名叫得出是哪个名字不在对方那里。"""
    problems = []
    for item in sorted(set(left) - set(right)):
        problems.append("%s: %s has %s, the other side does not (expected: one and the same set on both sides -- %s)"
                        % (label, label, item, why))
    for item in sorted(set(right) - set(left)):
        problems.append("%s: the other side has %s, the %s side does not (expected: one and the same set on both sides -- %s)"
                        % (label, item, label, why))
    return problems


EVIDENCE_LIMIT = 4000
PARAMS_HEADING = "params:"


def both_sides(entry, table, helped, problems):
    """判词 + **两边的原文**（`--api-json` 报的那一份，与 `--help <算子>` 渲染的那一份）。

    为什么：2026-10-04 这一族在 `operator='ik_takeover'` 上偶发红过一次（票面 Comments 已登记：
    只红那一次、单独跑三次全绿、同一二进制全量档全绿），而当时红里只有一句结论 —— 拿它判不出
    是哪一侧变了。判据红了要留下**判得动的证据**，不是只留一句结论（docs/agents/test-disciplines.md
    §1.3「红了先排除三个候选」的前提是先看得见那三样）。

    截断到 `EVIDENCE_LIMIT`：整份 `--help` 原样打进来会让结果文件那几行没法读，而出问题的那张
    参数表就在开头 —— 所以先给渲染出来的那一段（`params:` 之后），再给整份的截断。
    """
    declared = {param["name"]: (bool(param["required"]), bool(param["takes_value"]))
                for param in entry["params"]}
    helped_text = helped.stdout or ""
    params_at = helped_text.find(PARAMS_HEADING)
    table_section = (helped_text[params_at:params_at + EVIDENCE_LIMIT]
                     if params_at >= 0 else "(no params: section)")
    return "\n".join([
        "verdict: %s" % ("; ".join(problems) if problems else "(empty)"),
        "the table that was parsed (the product of help_param_table): %r" % (table,),
        "--- the side the exit --api-json reports: the params of %s ---" % entry["name"],
        json.dumps(declared, ensure_ascii=False, sort_keys=True),
        "--- the side the help renders: mmdm --help %s (after params:) ---" % entry["name"],
        table_section,
        "--- the side the help renders: the whole thing (truncated to %d characters) ---" % EVIDENCE_LIMIT,
        helped_text[:EVIDENCE_LIMIT],
        "--- command and exit code ---",
        "mmdm --help %s -> rc=%d (stdout %d characters in all; stderr: %s)"
        % (entry["name"], helped.returncode, len(helped_text), (helped.stderr or "(empty)")[:400]),
    ])


UNIT_LINE_PREFIX = "[ ok ] decl: "


def unit_decl_set(text, marker):
    """单测二进制那一行后面括号里的名单 —— 那几行是**换行续**的（join 写的），

    所以要从原始输出读，读不到就是 None（判据会红并把那行输出打出来）。
    """
    lines = text.splitlines()
    head = UNIT_LINE_PREFIX + marker
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped.startswith(head):
            continue
        names = stripped[len(head):].split()
        for tail in lines[index + 1:]:
            if tail.strip().endswith(")"):
                break
            names += [part for part in tail.split() if part]
        return names
    return None


def unit_decl_sets():
    """单测二进制报的那几份声明（名字的**另一份**期望值，不是被测实现的抄写）。"""
    _proc, text = run_unit("api-json")
    out = {key: unit_decl_set(text, marker) for key, marker in UNIT_DECL_MARKERS.items()}
    out["codes_line"] = [line.strip() for line in text.splitlines()
                         if UNIT_LINE_PREFIX + UNIT_CODES_LINE in line]
    out["text"] = text
    return out



#: 出口顶层那几把键（这一版钉着的那几把）：控制组拿它证明读到的是一份**真的**出口，不是空对象。
EXIT_TOP_LEVEL_KEYS = ("control_port", "exit_codes", "operators", "python_module", "schema", "version")


def session_block_problems(payload, text):
    """出口里那一块不许在：顶层键集合里没有它，整份文本里也没有那一行。空 = 一致。"""
    keys = set(payload) if isinstance(payload, dict) else set()
    problems = []
    missing = [key for key in EXIT_TOP_LEVEL_KEYS if key not in keys]
    if missing:
        problems.append("exit-keys: the export is not the object of keys it is contracted to be (missing %r,"
                        " it has %r): this criterion would spin on nothing" % (missing, sorted(keys)))
        return problems
    if DELETED_EXIT_KEY in keys:
        problems.append("exit-session-block: the machine-readable exit still carries a top-level %r block"
                        " (this version has no such family)" % DELETED_EXIT_KEY)
    marker = '"' + DELETED_EXIT_KEY + '":'
    if marker in text:
        problems.append("exit-session-line: the machine-readable exit still has a %r line" % marker)
    return problems


def session_section_problems(text):
    """那份文档里那一组不许在。空 = 一致。"""
    groups = skill_doc.doc_section_groups(text)
    if not groups:
        return ["doc-groups: the document has no group at all: this criterion would spin on nothing"]
    if DELETED_DOC_GROUP in groups:
        return ["doc-session-section: the document still carries the %r group (this version has no such"
                " family): %r" % (DELETED_DOC_GROUP, groups)]
    return []



class TheExitItselfTest(unittest.TestCase):
    """只读、无副作用、逐字节稳定。"""

    def test_it_exits_zero_and_prints_one_json_object(self):
        proc = run_mmdm("--api-json")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["schema"], API_SCHEMA, "the shape of the exit is pinned in the code (src/cli/api_json.h)")
        self.assertTrue(payload["version"], "the exit has to report the version (it is the one and only version literal of the document)")

    def test_the_version_it_reports_is_the_one_version_prints(self):
        proc, payload = api_exit()
        self.assertEqual(proc.returncode, 0, text_of(proc))
        printed = run_mmdm("--version")
        found = re.search(r"MikuMikuDream ([0-9.]+) \(tool version\)", printed.stdout)
        self.assertIsNotNone(found, printed.stdout + printed.stderr)
        self.assertEqual(payload["version"], found.group(1),
                         "the two exits each state a version: the packaged document would then hold two version literals")

    def test_it_only_reads_the_registry_and_leaves_nothing_on_disk(self):
        work = empty_cwd("read-only")
        proc, _payload = api_exit(cwd=work)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(os.listdir(work), [], "this exit created files in an empty directory: %s" % work)
        for line in proc.stdout.splitlines():
            self.assertFalse(line.startswith(("[OK]", "[INFO]", "[FAIL]")),
                             "the exit printed operator run output (it must not run a single operator): %r" % line)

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

class TheDeclaredSetsAreTwoWayTest(unittest.TestCase):
    """出口报的集合与「另一份读数」逐个对账（帮助 / 注册表单测二进制）。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.payload = api_exit()
        cls.help = run_mmdm("--help")

    def test_the_exit_ran(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertEqual(self.help.returncode, 0, text_of(self.help))

    def test_the_help_lists_exactly_the_visible_operators(self):
        """全局清单 == 注册表声明的**可见**集合（两向）。内部入口不进清单 —— 而它只是不进清单。"""
        listed = global_help_operators(self.help.stdout)
        visible = names_of(payload_operators(self.payload, visible=True))
        problems = set_problems("global-listing", listed, visible,
                                "the set of visible entries the help lists == the one the exit reports")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_registered_operator_is_still_reachable_by_name(self):
        """内部入口不列在清单里，但要**照样可被调用**：`--help <它>` 照样给完整参数表。"""
        for entry in payload_operators(self.payload):
            with self.subTest(operator=entry["name"]):
                helped = run_mmdm("--help", entry["name"])
                self.assertEqual(helped.returncode, 0, text_of(helped))
                self.assertTrue(helped.stdout.startswith(entry["name"] + ":"),
                                "the registry has it, --help does not render its page: %s" % helped.stdout)
                self.assertTrue(help_param_table(helped.stdout) or not entry["params"],
                                "the parameter table of the internal entry is empty: %s" % entry["name"])

    def test_every_operator_documents_exactly_the_parameters_it_declares(self):
        for entry in payload_operators(self.payload):
            with self.subTest(operator=entry["name"]):
                helped = run_mmdm("--help", entry["name"])
                self.assertEqual(helped.returncode, 0, text_of(helped))
                table = help_param_table(helped.stdout)
                declared = {param["name"]: (bool(param["required"]), bool(param["takes_value"]))
                            for param in entry["params"]}
                problems = set_problems("params(%s)" % entry["name"], set(table), set(declared),
                                        "the per-operator parameter sets (the table the help renders vs the one the exit reports)")
                #   红的时候**留下判得动的原文**：两边都打。
                #
                #   这一族红过一次（2026-10-04，operator='ik_takeover'，只红那一次、单独跑三次全绿、
                #   同一二进制全量档全绿），而当时留在这条判据里的只有一句结论
                #   「params(ik_takeover): 另一侧有 motion，而 params(ik_takeover) 这一侧没有」——
                #   拿它无法定位：是 `help_param_table` 的解析形状变了，还是 `--api-json` 那一侧的
                #   来源变了，还是并行时哪一处共享状态被踩。把两边的原文都打出来，下次复现时
                #   判词自己就是证据（票 18 硬要求 5；票面 Comments 已登记）。
                self.assertEqual(problems, [], both_sides(entry, table, helped, problems))
                for name, flags in declared.items():
                    self.assertEqual(table[name], flags,
                                     both_sides(entry, table, helped,
                                                ["%s --%s: the required / takes-value flags disagree with the rendered help"
                                                 % (entry["name"], name)]))

    def test_the_visible_partition_is_the_one_the_registry_unit_expects(self):
        decl = unit_decl_sets()
        self.assertIsNotNone(decl["internal"], "the unit binary did not report the internal set:\n%s" % decl["text"][:400])
        internal = names_of(payload_operators(self.payload, visible=False))
        problems = set_problems("internal", internal, decl["internal"],
                                "which entries are internal (the expectation the registry records for the tested binary vs the one the exit reports)")
        self.assertEqual(problems, [], "\n".join(problems))
        visible = names_of(payload_operators(self.payload, visible=True))
        self.assertEqual(sorted(internal + visible), names_of(payload_operators(self.payload)),
                         "the exit own visible + internal must be exactly all the operators (one missing means an operator whose visibility was not reported)")

    def test_needs_context_is_exactly_the_set_that_declares_a_poll(self):
        decl = unit_decl_sets()
        self.assertIsNotNone(decl["poll"], "the unit binary did not report the poll set:\n%s" % decl["text"][:400])
        needs = names_of([entry for entry in payload_operators(self.payload)
                          if entry["requires_context"]])
        problems = set_problems("requires-context", needs, decl["poll"],
                                "which entries need an execution context (the poll set vs the bit the exit reports)")
        self.assertEqual(problems, [], "\n".join(problems))
        for entry in payload_operators(self.payload):
            bits = entry["context_requirements"]
            self.assertEqual(entry["requires_context"], bool(bits),
                             "%s: requires_context contradicts context_requirements" % entry["name"])
            self.assertTrue(set(bits) <= {"window", "session", "ik_constraint_graph"},
                            "%s: reported context kinds that are not defined: %r" % (entry["name"], bits))

    def test_the_exit_code_table_is_one_table_with_four_values(self):
        rows = self.payload["exit_codes"]
        codes = [row["code"] for row in rows]
        self.assertEqual(sorted(codes), list(EXIT_CODES), "the exit code table is not those four values: %r" % codes)
        self.assertEqual(len(codes), len(set(codes)), "the same code showed up twice: %r" % codes)
        for row in rows:
            self.assertTrue(str(row["meaning"]).strip(), "the code %s has no human-readable sentence" % row["code"])
            self.assertTrue(str(row["outcomes"]).strip(), "the code %s does not say which states give it" % row["code"])
        decl = unit_decl_sets()
        self.assertTrue(decl["codes_line"], "the unit binary did not report that exit code table:\n%s" % decl["text"][:400])
        for code in EXIT_CODES:
            self.assertIn(str(code), decl["codes_line"][0],
                          "the line of the unit binary does not carry the code %s: %s" % (code, decl["codes_line"][0]))
        refusals = self.payload["python_module"]["refusals"]
        self.assertTrue(refusals, "the exit reports no refusal type at all")
        for row in refusals:
            self.assertEqual(row["exit_code"], 2,
                             "the code of a %s refusal is not 2 (a refusal has exactly one definition)" % row["exception"])

    def test_all_four_exit_codes_are_reachable_on_this_front_end(self):
        judged_yes = run_mmdm("version")
        self.assertEqual(judged_yes.returncode, 0, text_of(judged_yes))
        refused = run_mmdm("no_such_operator_at_all")
        self.assertEqual(refused.returncode, 2, text_of(refused))
        no_entry = run_mmdm("motion_restore_record", "--bone", "x", "--frame", "0")
        self.assertEqual(no_entry.returncode, 3,
                         "this front end has no such interactive entry => 3:\n%s" % text_of(no_entry))
        script = os.path.join(TMP, "crash.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("raise ValueError(%r)\n" % "boom")
        crashed = run_mmdm("-b", "--python", script)
        self.assertEqual(crashed.returncode, 1, "the script crashing on its own is 1:\n%s" % text_of(crashed))

    def test_the_named_classes_and_entries_exist_in_the_real_module(self):
        module = self.payload["python_module"]
        self.assertEqual(module["name"], "mmdm", "the module name is the one that gets imported")
        wanted_entries = [entry["name"] for entry in module["entries"]]
        wanted_refusals = [row["exception"] for row in module["refusals"]]
        script = os.path.join(TMP, "surface.py")
        source = ["import mmdm"]
        source.append("print(%r, [name for name in %r if callable(getattr(mmdm, name, None))])"
                     % ("ENTRY", tuple(wanted_entries)))
        source.append("print(%r, [name for name in %r if hasattr(mmdm, name)])"
                     % ("REFUSAL", tuple(wanted_refusals)))
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(source) + "\n")
        proc = run_mmdm("-b", "--python", script)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        fields = {}
        for line in proc.stdout.splitlines():
            key, _sep, value = line.partition(" ")
            if key in ("ENTRY", "REFUSAL"):
                fields[key] = ast.literal_eval(value)
        self.assertEqual(fields.get("ENTRY"), wanted_entries,
                         "the module entries the exit reports do not line up one by one with the callables in the real "
                         "module:\n%s" % text_of(proc))
        self.assertEqual(fields.get("REFUSAL"), wanted_refusals,
                         "the refusal types the exit reports do not line up one by one with the classes in the real "
                         "module:\n%s" % text_of(proc))



class TheVisibilityFilterCounterProofTest(unittest.TestCase):
    """反证：把一个入口的可见性翻成内部，全局清单那条判据必须红，并点名是哪一个。"""

    @classmethod
    def setUpClass(cls):
        cls.help = run_mmdm("--help")
        _proc, cls.payload = api_exit()

    def listing_problems(self, payload):
        """那条判据本身（帮助列出来的 == 出口说可见的），便于反证复用同一份判断。"""
        return set_problems("global-listing", global_help_operators(self.help.stdout),
                            names_of(payload_operators(payload, visible=True)),
                            "the set of visible entries the help lists == the one the exit reports")

    def test_the_control_arm_is_silent(self):
        self.assertEqual(self.listing_problems(self.payload), [])

    def test_marking_one_entry_internal_takes_it_out_of_the_listing_and_turns_it_red(self):
        payload = copy.deepcopy(self.payload)
        for entry in payload["operators"]:
            if entry["name"] == "bake":
                entry["visible"] = False
                break
        else:
            self.fail("there is no bake in the exit (the counter-evidence changed nothing)")
        problems = self.listing_problems(payload)
        self.assertTrue(problems,
                        "after turning one entry internal the whole-list criterion is still green => it spins on nothing")
        joined = "\n".join(problems)
        self.assertIn("bake", joined, "when it goes red it has to name which one: %s" % joined)
        self.assertIn("bake", global_help_operators(self.help.stdout),
                         "control group: the help lists it (it is visible today) -- what the criterion has to catch is the side where the exit says it is not visible")
        self.assertNotIn("bake", names_of(payload_operators(payload, visible=True)),
                         "this injection did not change the visibility => the counter-evidence did not change the thing being judged")

class TheSessionFamilyIsNotExportedTest(unittest.TestCase):
    """那一族在机读出口与包里那份文档里**都不在**了（票 08：`mmdm.session.*` 这一层整个消失）。

    【票 08 重锚】从前这一族判的是"出口里那一块 == 声明表 == 文档那一节（三份，双向，另加一份
    '执行器真的实现过哪几条'的读数）"。那一层删掉之后三份读数里只剩"没有"，所以主张换成**缺席**：
    顶层键里没有那一块、整份文本里没有那一行、那份文档里没有那一组。反证臂**留着**（把那一块塞回
    出口 / 把那一组塞回文档 ⇒ 必须红并点名它）。"声明表那一份 == 注册表"这一半今天住在
    tests/test_124_session_actions_are_operators.py（那一层还在，读的也是同一张表）。
    """

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.payload = api_exit()
        cls.raw = cls.proc.stdout
        cls.text = api_doc.api_doc_text(cls.payload)

    def test_the_export_has_no_session_block(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        problems = session_block_problems(self.payload, self.raw)
        self.assertEqual(problems, [], "\n".join(problems))
        #   控制组：这一份出口真的是那一份（不是一份空对象把上面两条都变成空转）。
        self.assertIn("operators", self.payload)
        self.assertIn("python_module", self.payload)

    def test_the_document_has_no_session_section(self):
        problems = session_section_problems(self.text)
        self.assertEqual(problems, [], "\n".join(problems))
        #   控制组：那份文档真的读得到组（不是"一组的影子都没有"）。
        self.assertGreaterEqual(len(skill_doc.doc_section_groups(self.text)), 2,
                                "the document has fewer than two groups: this criterion scans an empty thing")

    def test_the_document_and_the_export_are_still_reconciled(self):
        #   那一组不在之后，这份出口与那份文档仍然逐条对得上（不是"两边都空"）。
        self.assertEqual(api_doc.api_doc_problems(self.payload, self.text), [])

    # ---- 反证 ----

    def test_a_payload_that_still_carries_the_block_turns_it_red_and_names_it(self):
        payload = copy.deepcopy(self.payload)
        payload[DELETED_EXIT_KEY] = []
        doctored = self.raw + '"' + DELETED_EXIT_KEY + '": [],' + chr(10)
        problems = session_block_problems(payload, doctored)
        self.assertTrue(problems, "a payload that still carries that block is judged as fine => this"
                                  " criterion spins on nothing")
        joined = "\n".join(problems)
        self.assertIn(DELETED_EXIT_KEY, joined)
        self.assertIn("exit-session-line", joined)
        #   同一把键塞回出口、而那份文档一字节都没动：渲染不读那把键，于是"逐字节相同"看不见它 ——
        #   "文档 == 出口"那条对账自己必须红并点名它（判词在 tools/api_doc.py 的 _deleted_group_problems）。
        reconciled = api_doc.api_doc_problems(payload, self.text)
        self.assertIn("session-block", "\n".join(reconciled))

    def test_a_document_that_still_carries_that_section_turns_it_red_and_names_it(self):
        doctored = (self.text.rstrip(chr(10)) + chr(10) + chr(10) + DELETED_DOC_GROUP + chr(10) + chr(10)
                    + api_doc.API_DOC_SECTION_PREFIX + DELETED_DOC_ROW + chr(10) + chr(10)
                    + "a line that section carried when it was rendered" + chr(10))
        problems = session_section_problems(doctored)
        self.assertTrue(problems, "a document that still carries that group is judged as fine => this"
                                  " criterion spins on nothing")
        self.assertIn(DELETED_DOC_GROUP, "\n".join(problems))
        #   同一份文档喂给"文档 == 出口"那条对账：那一族**逐条小节**会被当成"出口没有的那一节"。
        reconciled = api_doc.api_doc_problems(self.payload, doctored)
        self.assertTrue(reconciled, "a document that grew sections the export does not report is still"
                                    " reconciled")
        self.assertIn(DELETED_DOC_ROW, "\n".join(reconciled))

class TheExitCodesHaveOneDefinitionTest(unittest.TestCase):
    """技术负责人登记的那一条：CLI 的退出码必须走注册表那**一份**定义。"""

    SOURCES = ("src/cli/main.cpp", "src/cli/embedded_python.cpp", "src/cli/embedded_python_module.cpp",
               "src/cli/embedded_python_host.cpp", "src/cli/api_json.cpp")
    #: 那个「不是拒绝」的哨兵 0 住在这两份里（它跟着函数搬：classify_pending() 在执行器那一份，
    #: refusal_exit_code() 在解释器与脚本入口那一份）。名单之外的那几份里 0 也在禁列。
    ZERO_SENTINEL_SOURCES = ("src/cli/embedded_python.cpp", "src/cli/embedded_python_host.cpp")
    #: main() 的返回只许是这几种：注册表那份定义，或者转发给一个同样问那份定义的函数
    #: （run_python_script 自己报的是 Python 前端的退出码，它内部也问同一份定义）。
    #:
    #: **票 03 加了一条成员**：run_session_gesture 是 --session 那一条手势的入口，它与 run_batch /
    #: run_data_dir_command 同族（每一处返回都问 exit_code_judged / exit_code_refused 那一份定义，
    #: 自己在 cli/session_host.cpp 里一个数字都不写）。这不是重锚：名单里的老成员一个字的读法都没变，
    #: 变的只是"同族的入口多了一个"，而这个入口的码由同一条判据（下面那三条 in 判定）看着。
    ALLOWED_RETURNS = ("mmdm::exit_code", "mmdm::print_python_info", "run_operator_command",
                       "run_data_dir_command", "run_batch", "mmdm::run_python_script",
                       "mmdm::run_session_gesture")
    #: bool parse_params() 那个辅助函数的返回值不是进程退出码（它返回「解析成功没有」）。
    BOOL_HELPER_RETURNS = ("true", "false")

    @classmethod
    def setUpClass(cls):
        cls.texts = {}
        for rel in cls.SOURCES:
            with open(os.path.join(ROOT, rel.replace("/", os.sep)), encoding="utf-8") as handle:
                cls.texts[rel] = handle.read()

    def test_no_front_end_returns_a_numeric_exit_code(self):
        """退出码不许以字面量出现在**报进程的码**那条路上。

        两档判：main.cpp 与 api_json.cpp（它们只报进程码）里一个数字字面量都不许有；
        ZERO_SENTINEL_SOURCES 那两份里 0 是允许的（「不是拒绝」那个哨兵值，不是进程码），
        但 1 / 2 / 3 一律不许 —— 那三个正是「判否 / 拒绝 / 没有这条入口」。
        """
        every = re.compile(r"return\s+[0-9]\s*;")
        refusal_codes = re.compile(r"return\s+[123]\s*;")
        hits = []
        for rel, body in sorted(self.texts.items()):
            pattern = refusal_codes if rel in self.ZERO_SENTINEL_SOURCES else every
            found = pattern.search(body)
            if found:
                hits.append("%s: %s" % (rel, found.group(0)))
        self.assertEqual(hits, [],
                         "there are still literal exit codes in the front end (the exit codes have exactly one "
                         "definition): %s" % hits)
        for rel in self.SOURCES:
            body = self.texts[rel]
            self.assertTrue("exit_code" in body,
                            "%s asks the registry definition nowhere at all" % rel)

    def test_every_exit_path_of_the_cli_asks_the_registry(self):
        main = self.texts["src/cli/main.cpp"]
        returns = [item.strip() for item in re.findall(r"return\s+([^;]+);", main)]
        bad = [item for item in returns
               if not item.startswith(self.ALLOWED_RETURNS)
               and item not in self.BOOL_HELPER_RETURNS]
        self.assertEqual(bad, [],
                         "these returns do not go through that one registry definition (only %s is allowed): %s"
                         % (self.ALLOWED_RETURNS, bad))
        for entry in ("exit_code_for(", "exit_code_refused(", "exit_code_judged("):
            self.assertIn(entry, main,
                          "src/cli/main.cpp has no %s -- who defines the code that path reports now?" % entry)

    def test_the_registry_still_defines_the_four_codes_in_one_place(self):
        with open(os.path.join(ROOT, "src", "operators", "registry.h"), encoding="utf-8") as handle:
            header = handle.read()
        for name in ("kExitJudgedYes", "kExitJudgedNo", "kExitRefused", "kExitNoEntry"):
            self.assertEqual(header.count(name), 1,
                             "%s shows up %d times in registry.h: the four codes are defined in exactly one place, writing "
                             "it a second time is a second map" % (name, header.count(name)))



if __name__ == "__main__":
    unittest.main(verbosity=2)
