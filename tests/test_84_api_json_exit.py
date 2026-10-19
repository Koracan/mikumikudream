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
                          SHORT_READING_MARK,
                          TMP,
                          UNIT_CODES_LINE,
                          UNIT_DECL_MARKERS,
                          FedReading,
                          ShortReading,
                          api_exit,
                          empty_cwd,
                          help_reading,
                          listing_reading,
                          require_well_formed,
                          run_mmdm,
                          short_reading_report,
                          text_of,
                          ways_cell_problems,
                          WAY_NAMES,
                          WAYS_KEY)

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
    declared = {param["name"]: bool(param["required"]) for param in entry["params"]}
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

class TheWayCellsAndTheNewNumberArriveTogetherTest(unittest.TestCase):
    """票 07 加了那两格、票 08 换了它们的**值**、票 R08 让算子面长出了看的方式那三个名字：
    形状变了（多了名字）、号一起变。

    射程（这一族只判 `mmdm.exe --api-json` 那一份字节）：
      * schema 是 `mmdm.api/9`，而旧号 `mmdm.api/8` 在整份字节里一个都不许出现（两个号同时出现，
        读者就不知道该按哪一份读）；
      * **每条算子**与**每条参数**都报出自己的 `ways`，值只含定序的那两个名字（参数那格可以是空的
        —— 那是"哪条路都不履行它"，票 08 起有这一档）—— 尺子是 api_json_support.ways_cell_problems
        （一处实现，反证也读它）；
      * 反证：把某一格从副本上摘掉 / 改成别的名字，那个尺子必须红并点名它。没有这一臂，这一族在
        "两格都在"与"它根本没判"之间分不开。
    它**不**判每条算子实际有哪几条路（那是声明与安装期那一侧的事，tests/test_142 按行对账），也
    不判某条参数的适用域对不对（tests/test_05 那一族按拒绝判）。
    """

    @classmethod
    def setUpClass(cls):
        cls.proc = run_mmdm("--api-json")
        cls.payload = json.loads(cls.proc.stdout) if cls.proc.returncode == 0 else {}

    def test_it_ran(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))

    def test_the_shape_it_reports_is_the_new_number(self):
        self.assertEqual(self.payload.get("schema"), API_SCHEMA,
                         "the exit still reports a schema other than the one this version promises")
        self.assertEqual(API_SCHEMA, "mmdm.api/9",
                         "this criterion pins the number the way cells arrived with; changing it here"
                         " without changing the criterion is how an old reading gets rewritten silently")

    def test_the_old_number_does_not_show_up_anywhere_in_the_bytes(self):
        self.assertNotIn("mmdm.api/8", self.proc.stdout,
                         "the old schema number is still in the bytes the exit prints: a reader would"
                         " not be able to tell which shape the two cells belong to")

    def test_every_operator_and_every_parameter_reports_its_ways(self):
        problems = ways_cell_problems(self.payload)
        self.assertEqual(problems, [], "\n".join(problems))
        #   这一条不许空转：它判过几格，报在这里（算子一格、参数一格）。
        operators = self.payload["operators"]
        cells = sum(1 for entry in operators) + sum(len(entry["params"]) for entry in operators)
        self.assertGreater(cells, 1, "the criterion judged %d way cell(s): it would not notice a missing"
                                     " one" % cells)
        print("[T84-ways] %d operator cells + %d parameter cells carry %r"
              % (len(operators), sum(len(entry["params"]) for entry in operators), list(WAY_NAMES)))

    def test_a_missing_or_renamed_way_cell_turns_it_red_and_names_it(self):
        """反证：从副本上摘掉一格 / 换成那个闭集外的名字 ⇒ 红并点名是哪个算子（哪个参数）。"""
        dropped_operator = copy.deepcopy(self.payload)
        dropped_operator["operators"][0].pop(WAYS_KEY, None)
        problems = ways_cell_problems(dropped_operator)
        self.assertTrue(problems, "an operator without that cell went green => this criterion spins on nothing")
        self.assertIn(dropped_operator["operators"][0]["name"], "\n".join(problems))
        dropped_param = copy.deepcopy(self.payload)
        victim = next(entry for entry in dropped_param["operators"] if entry["params"])
        victim["params"][0].pop(WAYS_KEY, None)
        problems = ways_cell_problems(dropped_param)
        self.assertTrue(problems, "a parameter without that cell went green => this criterion spins on nothing")
        self.assertIn(victim["params"][0]["name"], "\n".join(problems))
        renamed = copy.deepcopy(self.payload)
        renamed["operators"][0][WAYS_KEY] = ["both"]
        problems = ways_cell_problems(renamed)
        self.assertTrue(problems, "a way name outside the closed set went green")
        self.assertIn("both", "\n".join(problems))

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
        """全局清单 == 注册表声明的**可见**集合（两向）。内部入口不进清单 —— 而它只是不进清单。

        对账之前先判**这一页自己**成形没有（票 14）：读回来的清单短了一截时这一条不许说产品。
        """
        require_well_formed([listing_reading(self.help)])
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
                #   读数自己先成形（票 14）：短了一截时判词点名"这一趟读回来的读数"，不说产品。
                require_well_formed([help_reading(entry["name"], helped,
                                                 [str(param["name"]) for param in entry["params"]])])
                self.assertEqual(helped.returncode, 0, text_of(helped))
                self.assertTrue(helped.stdout.startswith(entry["name"] + ":"),
                                "the registry has it, --help does not render its page: %s" % helped.stdout)
                self.assertTrue(help_param_table(helped.stdout) or not entry["params"],
                                "the parameter table of the internal entry is empty: %s" % entry["name"])

    def test_every_operator_documents_exactly_the_parameters_it_declares(self):
        for entry in payload_operators(self.payload):
            with self.subTest(operator=entry["name"]):
                helped = run_mmdm("--help", entry["name"])
                #   读数自己先成形（票 14）：census 里那条现场（`--help ik_takeover_probe` 回来
                #   0 字符而 rc=0）当初就是从这里被说成"产品没渲染那个参数"的。
                require_well_formed([help_reading(entry["name"], helped,
                                                 [str(param["name"]) for param in entry["params"]])])
                self.assertEqual(helped.returncode, 0, text_of(helped))
                table = help_param_table(helped.stdout)
                declared = {param["name"]: bool(param["required"]) for param in entry["params"]}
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
                for name, required in declared.items():
                    #   "这一行写了 <value>"不再有第二种取值（每条参数都收一个值，开关型的值是 on / off）：
                    #   这一格因此判"它确实写了"，而"命令行那张表里一格 (flag) 都没有"由 test_27 那条
                    #   参数行判据钉住（一处事实一处判据，两处不各判一半）。
                    self.assertTrue(table[name][1],
                                    both_sides(entry, table, helped,
                                               ["%s --%s: the help renders this row without a value, and"
                                                " every parameter takes one" % (entry["name"], name)]))
                    self.assertEqual(table[name][0], required,
                                     both_sides(entry, table, helped,
                                                ["%s --%s: the required flag disagrees with the rendered help"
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

    def test_needs_context_is_exactly_the_set_that_answers_about_the_context(self):
        decl = unit_decl_sets()
        self.assertIsNotNone(decl["context_rule"],
                             "the unit binary did not report the context-rule set:\n%s" % decl["text"][:400])
        needs = names_of([entry for entry in payload_operators(self.payload)
                          if entry["requires_context"]])
        problems = set_problems("requires-context", needs, decl["context_rule"],
                                "which entries need an execution context (the context-rule set vs the bit the exit reports)")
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



class TheShortHelpReadingIsThisRunsReadingTest(unittest.TestCase):
    """反证（票 14）：**读数被剪短一截**时这一族说什么。

    两条现场都在这里：一条是 0 字符（`mmdm --help ik_takeover_probe -> rc=0 (stdout 0 characters in all)`），
    一条是少了最后一个参数那一行（`collapse` 少了 `pmx_ik_fold`）。剪的是**读数**：这台机器上没法让
    产品真的吐一份短页（那正是这一票的现场形状：复现不出来），所以"截短"由判据自己按字节做。

    装上成形检查：判词第一句是"这一趟读回来的 help 页短了一截"（点名算子、多少字符、缺了哪些行），
    并且**不说**产品没渲染那个参数；拿掉检查：同一份读数回到"另一侧有它、帮助这一侧没有"
    —— 那就是这一票要改的那句话。
    """

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        #   反证拿哪一个算子：声明参数最多的那一个（它的最后一行一定是一条参数行）。
        entries = payload_operators(cls.payload)
        _count, cls.name = max((len(entry.get("params") or []), str(entry.get("name")))
                               for entry in entries)
        cls.entry = [entry for entry in entries if str(entry.get("name")) == cls.name][0]
        cls.declared = [str(param.get("name")) for param in cls.entry.get("params") or []]
        cls.page_proc = run_mmdm("--help", cls.name)
        cls.listing_proc = run_mmdm("--help")
        print("[T84-reading] the counter-evidence reads --help %s (%d declared parameter(s)); the listing"
              " is %d characters" % (cls.name, len(cls.declared), len(cls.listing_proc.stdout or "")))

    def reading(self, text, rc=0):
        return help_reading(self.name, FedReading(text, rc=rc), self.declared)

    def cut_at_a_line_boundary(self):
        """剪在**一行的边界**上：最后一个参数那一行整行丢掉，其余逐字不变。"""
        return "".join((self.page_proc.stdout or "").splitlines(True)[:-1])

    # ---- 控制组：真读数必须成形 ----

    def test_a_complete_reading_is_judged_well_formed(self):
        """**真读数**必须成形（不然成形检查本身就是个噪声源：它会把好读数也拦下来）。"""
        for label, proc, problems in (self.reading(self.page_proc.stdout),
                                      listing_reading(self.listing_proc)):
            self.assertEqual(problems, [], "%s was judged short although it is the real reading" % label)

    # ---- 装上检查：这一趟读回来的读数短了一截 ----

    def test_a_reading_that_came_back_with_zero_characters_is_named_as_this_runs_reading(self):
        reading = self.reading("")
        self.assertTrue(reading[2], "a reading that came back with 0 characters was judged well formed")
        report = short_reading_report(*reading)
        print("[T84-reading] the same reading, 0 characters, rc=0:\n%s" % report)
        self.assertIn(SHORT_READING_MARK, report)
        self.assertIn(self.name, report)
        self.assertIn("0 character", report)
        self.assertIn(self.declared[0], report,
                      "the report has to name which rows are missing: %s" % report)
        self.assertNotIn("does not render", report,
                         "a short reading must not be told as the product not rendering it: %s" % report)
        with self.assertRaises(ShortReading):
            require_well_formed([reading])

    def test_a_page_that_lost_its_last_row_is_named_as_this_runs_reading(self):
        page = self.cut_at_a_line_boundary()
        reading = self.reading(page)
        self.assertTrue(reading[2], "a page that lost its last parameter row was judged well formed")
        report = short_reading_report(*reading)
        print("[T84-reading] the same page, cut at a line boundary:\n%s" % report)
        self.assertIn(SHORT_READING_MARK, report)
        self.assertIn(self.name, report)
        self.assertIn("%d character" % len(page), report,
                      "the report has to say how many characters came back: %s" % report)
        self.assertIn(self.declared[-1], report,
                      "the report has to name which row is missing: %s" % report)
        self.assertNotIn("does not render", report)

    def test_a_listing_that_stops_inside_a_pair_is_named_as_this_runs_reading(self):
        """全局清单那一页：剪在**一对的边界**上（最后一个说明行丢掉）—— 最后那个入口就没有说明行了。"""
        text = "".join((self.listing_proc.stdout or "").splitlines(True)[:-1])
        reading = listing_reading(FedReading(text))
        self.assertTrue(reading[2], "a listing that lost its last summary line was judged well formed")
        report = short_reading_report(*reading)
        print("[T84-reading] the same listing, cut inside a pair:\n%s" % report)
        self.assertIn(SHORT_READING_MARK, report)
        self.assertIn("stops in the middle of a pair", report)

    def test_a_complete_reading_that_disagrees_with_the_exit_still_reds(self):
        """**成形检查不许吃掉真红**：读数成形、而**出口那一侧**与它不一致 ⇒ 对账那一条照旧红并点名。

        这就是「产品与出口真的不一致」那一侧：成形检查只判读数自己的形状（这一页两处渲染是否一致），
        它管不着"出口声明的集合" —— 一份成形的读数照样要过对账。
        """
        page = run_mmdm("--help", self.name)
        shape = help_reading(self.name, page, self.declared)
        self.assertEqual(shape[2], [], "the real page of %s is not well formed: %r"
                         % (self.name, shape[2]))
        table = help_param_table(page.stdout)
        declared = {str(param["name"]): bool(param["required"]) for param in self.entry["params"]}
        declared.pop(self.declared[-1])          # 出口那一侧少报一个（读完的读数一字未动）
        problems = set_problems("params(%s)" % self.name, set(table), set(declared),
                                "the per-operator parameter sets (the table the help renders vs the"
                                " one the exit reports)")
        print("[T84-reading] a complete reading against a declaration that lost --%s: %s"
              % (self.declared[-1], problems[0]))
        self.assertTrue(problems, "a declaration that disagrees with a complete reading stayed green")
        self.assertIn(self.declared[-1], problems[0])

    # ---- 拿掉检查：同一份读数回到今天那句话 ----

    def test_without_the_shape_check_the_same_reading_blames_the_product(self):
        """**今天的样子**：拿掉成形检查、把这份 0 字符的读数直接交给对账那一条 ⇒ 判词说
        "另一侧有它、帮助这一侧没有"，而"0 字符"只写在证据那一段里（census 那条现场逐字如此）。"""
        helped = FedReading("")
        table = help_param_table(helped.stdout)
        declared = {param["name"]: bool(param["required"]) for param in self.entry["params"]}
        problems = set_problems("params(%s)" % self.name, set(table), set(declared),
                                "the per-operator parameter sets (the table the help renders vs the"
                                " one the exit reports)")
        print("[T84-reading] the same reading without the shape check: %d problem(s), the first one:"
              " %s" % (len(problems), problems[0]))
        self.assertTrue(problems, "an empty reading has to come out as today's wording without the check")
        self.assertIn("the params(%s) side does not" % self.name, " ".join(problems))
        self.assertIn(self.declared[-1], " ".join(problems))
        self.assertNotIn(SHORT_READING_MARK, " ".join(problems))
        evidence = both_sides(self.entry, table, helped, problems)
        self.assertIn("stdout 0 characters in all", evidence,
                      "the only place today's wording says how many characters came back is the"
                      " evidence block")


class TheVisibilityFilterCounterProofTest(unittest.TestCase):
    """反证：把一个入口的可见性翻成内部，全局清单那条判据必须红，并点名是哪一个。"""

    @classmethod
    def setUpClass(cls):
        cls.help = run_mmdm("--help")
        _proc, cls.payload = api_exit()

    def listing_problems(self, payload):
        """那条判据本身（帮助列出来的 == 出口说可见的），便于反证复用同一份判断。

        读回来的那一页先过成形检查（票 14）：短了一截时这一条不许说产品 —— 那是读数事故。
        """
        require_well_formed([listing_reading(self.help)])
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
