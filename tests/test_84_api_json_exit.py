#!/usr/bin/env python3
"""机器可读的那一份出口（`mmdm --api-json`）与它身上判的那几件事。

判的是行为与集合，不是措辞：

* **只读**：跑它不执行任何算子、不在磁盘上留任何文件（与 --version / --python-info 同族），
  多给一个参数按「拒绝」处理（退出码 2，且 stdout 一个字节都不许有）。
* **名字集合**：出口里的算子名集合 == `mmdm --help` 列出的入口集合（双向）。
  （内部入口今天也列在 CLI 的帮助里 —— 那 21 个名字是既有判据钉着的兼容性承诺，见
  tests/test_27_invalid_params_exit_code.py；所以这里判「同一个集合」，而可见/内部的划分
  由另一条用例拿注册表单测二进制的那份期望来对账。）
* **逐算子参数集合**：出口里每个算子的参数名集合 == `mmdm --help <算子>` 渲染的那张表（双向，
  连 required / takes-value 两个标记一起对）。
* **可见性**：内部集合 == 注册表单测二进制报的「exactly the acceptance instruments are internal」。
* **是否需要执行上下文**：需要上下文的集合 == 单测二进制报的「exactly these entries declare a poll」，
  且每个算子的 requires_context 与它那几位 context_requirements 自洽。
* **退出码**：四个码各出现一次，且 == 单测二进制与 CLI 实测的那一套（0/1/2/3 都能在命令行上打到）。
* **拒绝类型**：出口报的那些类名与入口名在**真的那个** mmdm 模块里逐个存在（不是抄一份名字）。
* **文档渲染**：从这份出口渲染出来的那份 Python API 文档逐字节稳定、版本字面量只有一处、
  没有绝对路径、没有日期、行尾恒 LF；以及它与出口**双向**对账（反证见 CounterProofTest）。
"""
import ast
import copy
import hashlib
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
import portable_common as common   # noqa: E402

# 判据自己那两条共用读法（帮助的入口清单与逐算子参数表）：从既有模块借，**不抄一份**。
from test_27_invalid_params_exit_code import global_help_operators  # noqa: E402
from test_27_invalid_params_exit_code import help_param_table  # noqa: E402
from test_83_operator_declarations import run_unit  # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
TMP = os.path.join(BUILD, "test-tmp", "t84-api-json")

API_SCHEMA = "mmdm.api/1"
#: 退出码那四个值（判据自己写一份期望：它来自 ADR-0024 那张表，不是被测代码造出来的）。
EXIT_CODES = (0, 1, 2, 3)
#: 单测二进制里那两份声明集合的标记（名字的**另一份**期望值在那里）。
UNIT_DECL_MARKERS = {
    "poll": "exactly these entries declare a poll (",
    "internal": "exactly the acceptance instruments are internal (",
}
#: 单测二进制里那张退出码表的那一行。
UNIT_CODES_LINE = "one status -> exit code table (0 judged yes / 1 judged no / 2 refused / 3 no entry)"


def run_mmdm(*argv, cwd=None, timeout=900):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd or ROOT)


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def empty_cwd(name):
    path = os.path.join(TMP, name)
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path, exist_ok=True)
    return path


def api_exit(*argv, cwd=None):
    proc = run_mmdm("--api-json", *argv, cwd=cwd)
    return proc, json.loads(proc.stdout)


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
        problems.append("%s: %s 这一侧有 %s，另一侧没有（期望：两侧同一份集合 —— %s）"
                        % (label, label, item, why))
    for item in sorted(set(right) - set(left)):
        problems.append("%s: 另一侧有 %s，而 %s 这一侧没有（期望：两侧同一份集合 —— %s）"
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
                     if params_at >= 0 else "(没有 params: 那一段)")
    return "\n".join([
        "判词：%s" % ("; ".join(problems) if problems else "(空)"),
        "解析出来的那张表（help_param_table 的产物）：%r" % (table,),
        "--- 出口 --api-json 报的这一侧：%s 的 params ---" % entry["name"],
        json.dumps(declared, ensure_ascii=False, sort_keys=True),
        "--- 帮助渲染的那一侧：mmdm --help %s （params: 之后）---" % entry["name"],
        table_section,
        "--- 帮助渲染的那一侧：整份（截断到 %d 字符）---" % EVIDENCE_LIMIT,
        helped_text[:EVIDENCE_LIMIT],
        "--- 命令与退出码 ---",
        "mmdm --help %s -> rc=%d（stdout 共 %d 字符；stderr：%s）"
        % (entry["name"], helped.returncode, len(helped_text), (helped.stderr or "(空)")[:400]),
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
        self.assertEqual(os.listdir(work), [], "这个出口在空目录里产生了文件：%s" % work)
        for line in proc.stdout.splitlines():
            self.assertFalse(line.startswith(("[OK]", "[INFO]", "[FAIL]")),
                             "出口里出现了算子的运行输出（它不许执行任何算子）：%r" % line)

    def test_two_runs_are_byte_identical(self):
        first = run_mmdm("--api-json").stdout.encode("utf-8")
        second = run_mmdm("--api-json").stdout.encode("utf-8")
        self.assertEqual(hashlib.sha256(first).hexdigest(), hashlib.sha256(second).hexdigest(),
                         "two runs of the exit from the same build produce different bytes => the packaged document cannot be byte-for-byte reproducible")

    def test_an_extra_argument_is_refused_and_nothing_is_printed(self):
        proc = run_mmdm("--api-json", "junk")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("takes no arguments", text_of(proc))
        self.assertEqual(proc.stdout, "", "拒绝 = 什么都没做：stdout 不许有半份 JSON\n%s" % proc.stdout)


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
                                "注册表里有它，--help 却给不出它那一页：%s" % helped.stdout)
                self.assertTrue(help_param_table(helped.stdout) or not entry["params"],
                                "内部入口的参数表是空的：%s" % entry["name"])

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
                                                ["%s --%s：required / takes-value 两个标记与帮助渲染的不一致"
                                                 % (entry["name"], name)]))

    def test_the_visible_partition_is_the_one_the_registry_unit_expects(self):
        decl = unit_decl_sets()
        self.assertIsNotNone(decl["internal"], "单测二进制没报内部集合：\n%s" % decl["text"][:400])
        internal = names_of(payload_operators(self.payload, visible=False))
        problems = set_problems("internal", internal, decl["internal"],
                                "which entries are internal (the expectation the registry records for the tested binary vs the one the exit reports)")
        self.assertEqual(problems, [], "\n".join(problems))
        visible = names_of(payload_operators(self.payload, visible=True))
        self.assertEqual(sorted(internal + visible), names_of(payload_operators(self.payload)),
                         "the exit own visible + internal must be exactly all the operators (one missing means an operator whose visibility was not reported)")

    def test_needs_context_is_exactly_the_set_that_declares_a_poll(self):
        decl = unit_decl_sets()
        self.assertIsNotNone(decl["poll"], "单测二进制没报 poll 集合：\n%s" % decl["text"][:400])
        needs = names_of([entry for entry in payload_operators(self.payload)
                          if entry["requires_context"]])
        problems = set_problems("requires-context", needs, decl["poll"],
                                "which entries need an execution context (the poll set vs the bit the exit reports)")
        self.assertEqual(problems, [], "\n".join(problems))
        for entry in payload_operators(self.payload):
            bits = entry["context_requirements"]
            self.assertEqual(entry["requires_context"], bool(bits),
                             "%s：requires_context 与 context_requirements 自相矛盾" % entry["name"])
            self.assertTrue(set(bits) <= {"window", "session", "ik_constraint_graph"},
                            "%s：报出了没定义的那几样上下文：%r" % (entry["name"], bits))

    def test_the_exit_code_table_is_one_table_with_four_values(self):
        rows = self.payload["exit_codes"]
        codes = [row["code"] for row in rows]
        self.assertEqual(sorted(codes), list(EXIT_CODES), "退出码表不是那四个值：%r" % codes)
        self.assertEqual(len(codes), len(set(codes)), "同一个码出现了两次：%r" % codes)
        for row in rows:
            self.assertTrue(str(row["meaning"]).strip(), "码 %s 没有一句人话" % row["code"])
            self.assertTrue(str(row["outcomes"]).strip(), "码 %s 没有说它由哪些状态给出" % row["code"])
        decl = unit_decl_sets()
        self.assertTrue(decl["codes_line"], "单测二进制没报那张退出码表：\n%s" % decl["text"][:400])
        for code in EXIT_CODES:
            self.assertIn(str(code), decl["codes_line"][0],
                          "单测二进制那行里没有码 %s：%s" % (code, decl["codes_line"][0]))
        refusals = self.payload["python_module"]["refusals"]
        self.assertTrue(refusals, "the exit reports no refusal type at all")
        for row in refusals:
            self.assertEqual(row["exit_code"], 2,
                             "%s 这一类拒绝的码不是 2（拒绝只有一份定义）" % row["exception"])

    def test_all_four_exit_codes_are_reachable_on_this_front_end(self):
        judged_yes = run_mmdm("version")
        self.assertEqual(judged_yes.returncode, 0, text_of(judged_yes))
        refused = run_mmdm("no_such_operator_at_all")
        self.assertEqual(refused.returncode, 2, text_of(refused))
        no_entry = run_mmdm("motion_restore_record", "--bone", "x", "--frame", "0")
        self.assertEqual(no_entry.returncode, 3,
                         "这个前端没有这条交互入口 ⇒ 3：\n%s" % text_of(no_entry))
        script = os.path.join(TMP, "crash.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("raise ValueError(%r)\n" % "boom")
        crashed = run_mmdm("-b", "--python", script)
        self.assertEqual(crashed.returncode, 1, "脚本自己崩了是 1：\n%s" % text_of(crashed))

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
                         "出口报的模块入口与**真的那个模块**里的可调用逐个对不上：\n%s" % text_of(proc))
        self.assertEqual(fields.get("REFUSAL"), wanted_refusals,
                         "出口报的拒绝类型与**真的那个模块**里的类逐个对不上：\n%s" % text_of(proc))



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
        self.assertIn("bake", joined, "红的话里必须点名是哪一个：%s" % joined)
        self.assertIn("bake", global_help_operators(self.help.stdout),
                         "control group: the help lists it (it is visible today) -- what the criterion has to catch is the side where the exit says it is not visible")
        self.assertNotIn("bake", names_of(payload_operators(payload, visible=True)),
                         "this injection did not change the visibility => the counter-evidence did not change the thing being judged")

class TheCatalogIsTheOnlyLanguageListTest(unittest.TestCase):
    """包里「有哪几种语言」只有一个来源：那份语言目录（按**它自己声明的形状**读）。

    为什么单独判：打包器读错形状的那一次，整条快档被共享前置阶段短路（README 的文件名变成一行
    注释，200 个字符），而当时判据只管「渲染出来的那一份」，没管「语言名单从哪儿来」。
    """

    @classmethod
    def setUpClass(cls):
        cls.catalog = os.path.join(ROOT, common.I18N_CATALOG_REL.replace("/", os.sep))

    def fake_catalog(self, name, body):
        os.makedirs(TMP, exist_ok=True)
        path = os.path.join(TMP, name)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(body)
        return path

    def test_the_language_set_is_exactly_what_the_catalog_declares(self):
        self.assertTrue(os.path.isfile(self.catalog), "语言目录不在：%s" % self.catalog)
        languages = common.catalog_languages()
        self.assertEqual(languages, common.package_languages(),
                         "the language list the packer uses is not the one the catalog declares itself")
        self.assertGreaterEqual(len(languages), 2,
                                "只读到一种语言：这份目录带着每一种语言（用户按自己的区域选）：%r" % (languages,))

    def test_every_data_row_of_the_real_catalog_has_the_three_declared_fields(self):
        with open(self.catalog, encoding="utf-8") as handle:
            rows = handle.read().split("\n")
        data = [(number, row) for number, row in enumerate(rows, 1)
                if row.strip() and not row.startswith("#")]
        self.assertGreaterEqual(len(data), 4, "只读到 %d 行数据：这条判据扫的是个空" % len(data))
        for number, row in data:
            self.assertEqual(len(row.split("\t")), 3,
                             "第 %d 行不是三个 TAB 分隔的字段：%r" % (number, row[:60]))

    def test_a_comment_line_is_not_mistaken_for_a_language(self):
        """注释行是**忽略**，不是一种语言（它曾经被当成一种语言 ⇒ 文件名变成 200 字注释）。"""
        with open(self.catalog, encoding="utf-8") as handle:
            body = handle.read()
        noisy = "# 这一行是注释，不是一种语言\n" + body + "\n# 收尾也是一行注释\n"
        path = self.fake_catalog("with-comment.tsv", noisy)
        self.assertEqual(common.catalog_languages(path), common.catalog_languages(),
                         "after adding comment lines the language set that is read changed: the comments were taken for languages")
        real = set(common.catalog_languages())
        self.assertNotIn("这一行是注释", real, "a comment line was read as a language")

    def test_a_row_that_is_not_three_fields_is_red_and_names_the_line(self):
        """反证：一行数据少了字段 ⇒ 红，并点名行号与那一行。"""
        path = self.fake_catalog("short-row.tsv", "action.quit\ten\n"
                                 + open(self.catalog, encoding="utf-8").read())
        with self.assertRaises(ValueError) as caught:
            common.catalog_languages(path)
        joined = str(caught.exception)
        self.assertIn("line 1", joined, joined)
        self.assertIn("2 TAB separated fields", joined, joined)

    def test_a_row_with_an_empty_language_is_red(self):
        path = self.fake_catalog("empty-lang.tsv", "action.quit\t\tQuit\n"
                                 + open(self.catalog, encoding="utf-8").read())
        with self.assertRaises(ValueError) as caught:
            common.catalog_languages(path)
        self.assertIn("line 1", str(caught.exception))

    def test_the_text_column_is_not_mistaken_for_a_language(self):
        """读错列的另一种形态：语言集合与界面文案集合撞上了就说明读到了文本列。"""
        real = set(common.catalog_languages())
        texts = set()
        with open(self.catalog, encoding="utf-8") as handle:
            for row in handle.read().split("\n"):
                if row.strip() and not row.startswith("#"):
                    texts.add(row.split("\t")[2])
        self.assertFalse(real & texts,
                         "语言集合与界面文案集合撞上了：读错了列（%r）" % sorted(real & texts)[:3])

    def test_a_missing_catalog_is_red_and_names_the_path(self):
        missing = os.path.join(TMP, "no-such-catalog.tsv")
        with self.assertRaises(ValueError) as caught:
            common.catalog_languages(missing)
        joined = str(caught.exception)
        self.assertIn(missing, joined, "红的话里必须点名缺的是哪一份：%s" % joined)
        self.assertIn(common.I18N_CATALOG_REL, joined,
                      "红的话里还要说清那份目录在仓库的哪儿：%s" % joined)

    def test_there_is_no_second_language_list_left_in_tools(self):
        """「目录缺了就退化成一种语言」那个回落已经删掉：目录不在时是红，不是悄悄少一种。"""
        self.assertFalse(hasattr(common, "PRODUCT_UI_LANGUAGE"),
                         "portable_common still keeps the fallback to a single interface language: the catalog is the only source")
        hits = []
        for name in sorted(os.listdir(TOOLS)):
            if name.endswith(".py"):
                with open(os.path.join(TOOLS, name), encoding="utf-8", errors="replace") as handle:
                    if "PRODUCT_UI_LANGUAGE" in handle.read():
                        hits.append(name)
        self.assertEqual(hits, [], "还有文件在读那个回落常量：%s" % hits)

class TheRenderedDocumentTest(unittest.TestCase):
    """从出口渲染出来的那份文档（不需要包：渲染器本身也是被测实现的一半）。"""

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.text = api_doc.api_doc_text(cls.payload)

    def test_rendering_twice_gives_the_same_bytes(self):
        self.assertEqual(self.text, api_doc.api_doc_text(self.payload),
                         "rendering the same exit twice does not give the same bytes => the package cannot be byte-for-byte reproducible")

    def test_the_version_literal_appears_exactly_once(self):
        version = self.payload["version"]
        self.assertEqual(self.text.count(version), 1,
                         "文档里有 %d 处版本字面量（只许有出口报的那一处）" % self.text.count(version))

    def test_no_machine_path_and_no_date_in_the_document(self):
        needles = common.machine_path_needles()
        self.assertTrue(needles, "the needles are empty => this criterion spins on nothing")
        hits = [needle for needle in needles if needle in self.text]
        self.assertEqual(hits, [], "文档里出现了构建机的绝对路径：%r" % hits)
        dates = re.findall(r"[0-9]{4}-[0-9]{2}-[0-9]{2}|\b[0-9]{2}:[0-9]{2}:[0-9]{2}\b", self.text)
        self.assertEqual(dates, [], "文档里出现了日期/时刻（不许有生成时间）：%r" % dates)

    def test_the_line_endings_are_lf_only(self):
        self.assertNotIn("\r", self.text, "the document holds a CR: the line endings have to stay LF (ADR-0016)")

    def test_the_document_and_the_exit_agree(self):
        self.assertEqual(api_doc.api_doc_problems(self.payload, self.text), [])


class CounterProofTest(unittest.TestCase):
    """反证：把「出口变了 / 文档变了」的那一样改坏，判据必须红并点名。"""

    @classmethod
    def setUpClass(cls):
        _proc, cls.payload = api_exit()
        cls.text = api_doc.api_doc_text(cls.payload)

    def test_a_fake_visible_operator_in_the_registry_turns_it_red_and_names_it(self):
        """出口里多一个可见算子而文档没跟着长 ⇒ 红，并点名是哪一个算子。"""
        payload = copy.deepcopy(self.payload)
        payload["operators"].append({"name": "fake_probe", "summary": "a fake entry",
                                     "visible": True, "requires_context": False,
                                     "context_requirements": [], "writes_edit_data": False,
                                     "params": []})
        problems = api_doc.api_doc_problems(payload, self.text)
        self.assertTrue(problems, "the exit gained a visible operator and the criterion is still green => it spins on nothing")
        joined = "\n".join(problems)
        self.assertIn("fake_probe", joined, "红的话里必须点名那个算子：%s" % joined)
        self.assertIn("no section", joined, joined)
        self.assertEqual(api_doc.api_doc_problems(payload, api_doc.api_doc_text(payload)), [],
                         "rendering the same exit once turns it green => the red just now came from that old document, not from the criterion itself")

    def test_a_section_the_exit_does_not_report_turns_it_red(self):
        payload = copy.deepcopy(self.payload)
        payload["operators"] = [entry for entry in payload["operators"] if entry["name"] != "bake"]
        problems = api_doc.api_doc_problems(payload, self.text)
        self.assertTrue(problems, "the exit under-reports a visible operator and the criterion is still green")
        joined = "\n".join(problems)
        self.assertIn("bake", joined, "红的话里必须点名多出来的那一节：%s" % joined)

    def test_deleting_one_section_from_the_document_turns_it_red(self):
        text = self.text
        start = text.index(api_doc.API_DOC_SECTION_PREFIX + "bake")
        end = text.index(api_doc.API_DOC_SECTION_PREFIX, start + 10)
        problems = api_doc.api_doc_problems(self.payload, text[:start] + text[end:])
        self.assertTrue(problems, "deleting a section of the document and the criterion is still green")
        self.assertIn("bake", "\n".join(problems))

    def test_one_parameter_flag_drifting_turns_it_red(self):
        text = self.text.replace("| --model | yes | yes |", "| --model | no | yes |", 1)
        self.assertNotEqual(text, self.text, "这一条注入没有改到任何字节 ⇒ 它判不了任何东西")
        problems = api_doc.api_doc_problems(self.payload, text)
        self.assertTrue(problems, "改了一个参数标记而判据还是绿的")
        joined = "\n".join(problems)
        self.assertIn("model", joined, joined)
        self.assertIn("param-drift", joined, joined)

    def test_a_second_version_literal_turns_it_red(self):
        problems = api_doc.api_doc_problems(self.payload, self.text + self.payload["version"] + "\n")
        self.assertTrue(problems, "文档里有第二处版本字面量而判据还是绿的")
        self.assertIn("version-literal", "\n".join(problems))


class TheExitCodesHaveOneDefinitionTest(unittest.TestCase):
    """技术负责人登记的那一条：CLI 的退出码必须走注册表那**一份**定义。"""

    SOURCES = ("src/cli/main.cpp", "src/cli/embedded_python.cpp", "src/cli/api_json.cpp")
    #: main() 的返回只许是这几种：注册表那份定义，或者转发给一个同样问那份定义的函数
    #: （run_python_script 自己报的是 Python 前端的退出码，它内部也问同一份定义）。
    ALLOWED_RETURNS = ("mmdm::exit_code", "mmdm::print_python_info", "run_operator_command",
                       "run_data_dir_command", "run_batch", "mmdm::run_python_script")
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
        embedded_python.cpp 里 0 是允许的（refusal_exit_code() 的「不是拒绝」那个哨兵值，
        不是进程码），但 1 / 2 / 3 一律不许 —— 那三个正是「判否 / 拒绝 / 没有这条入口」。
        """
        every = re.compile(r"return\s+[0-9]\s*;")
        refusal_codes = re.compile(r"return\s+[123]\s*;")
        hits = []
        for rel, body in sorted(self.texts.items()):
            pattern = every if rel != "src/cli/embedded_python.cpp" else refusal_codes
            found = pattern.search(body)
            if found:
                hits.append("%s: %s" % (rel, found.group(0)))
        self.assertEqual(hits, [],
                         "前端里还有字面量退出码（退出码只有一份定义）：%s" % hits)
        for rel in self.SOURCES:
            body = self.texts[rel]
            self.assertTrue("exit_code" in body,
                            "%s 里一处都没问注册表那份定义" % rel)

    def test_every_exit_path_of_the_cli_asks_the_registry(self):
        main = self.texts["src/cli/main.cpp"]
        returns = [item.strip() for item in re.findall(r"return\s+([^;]+);", main)]
        bad = [item for item in returns
               if not item.startswith(self.ALLOWED_RETURNS)
               and item not in self.BOOL_HELPER_RETURNS]
        self.assertEqual(bad, [],
                         "这些 return 没有走注册表那份定义（只许 %s）：%s"
                         % (self.ALLOWED_RETURNS, bad))
        for entry in ("exit_code_for(", "exit_code_refused(", "exit_code_judged("):
            self.assertIn(entry, main,
                          "src/cli/main.cpp 里没有 %s —— 那条路现在报的是谁定义的码？" % entry)

    def test_the_registry_still_defines_the_four_codes_in_one_place(self):
        with open(os.path.join(ROOT, "src", "operators", "registry.h"), encoding="utf-8") as handle:
            header = handle.read()
        for name in ("kExitJudgedYes", "kExitJudgedNo", "kExitRefused", "kExitNoEntry"):
            self.assertEqual(header.count(name), 1,
                             "%s 在 registry.h 里出现 %d 次：那四个码的**定义**只有一处，"
                             "别处再写一遍就是又一份映射" % (name, header.count(name)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
