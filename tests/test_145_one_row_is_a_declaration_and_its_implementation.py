#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一行 = 声明 + 实现：字符串门那一族符号不再存在；每一行都带着它自己那两个实施格。

判几件事，全是**集合判据**（命中的每一条都点名文件与行号；空集一律红 —— 空集什么都没判）：

* **字符串门那一族符号在 src/ 与 tests/ 里一次都不出现**：接口、答案结构、两侧的实现类、参数收集、
  前置判定、名字分派。那一族名字不是承诺，所以清单不留版本：这一条判的是"那扇门有没有原样长回来"。
  射程：它判的是**整个仓库里那两个目录的源码文本**（含注释），不判二进制、不判行为。
* **这一族的实现里没有自己的一套收参数与解析**：session_rows.cpp / session_decls.cpp 里没有
  collect / value_of / refused / parse_int / parse_double 这一族东西 —— 参数按声明由框架收好，值从
  Params 按名字取，文本到类型的转换只在算子层那一处（operators/registry.cpp）。
* **每一行的实现都在**（两向）：声明表每一行最后一格是一个符号，那个符号在 session_rows.h 里声明
  一次、在 session_rows.cpp 里定义一次；反过来，定义了的每一个符号都被表里某一行点到。
* **窗口自己的那几件杂务只有一处**：四个前端调算子的那条路上 Way::Invoke 只出现一次（借上下文与
  那一处 call_operator 都在那里），"跑之前交像素 / 跑完问那一拍"各只出现一次且挨着它；抓窗口那一套
  （先把会话交给窗口、抽一遍事件、把"这一段点了名"那一位付掉）只在界面层那一条算子的实现里。

每条判据都带一条反证：同一个判定函数喂坏读数（多一行重复的杂务 / 少一个符号定义 / 空表）必须红。
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

#   表那一份唯一读法，以及它自己带着的那条路径（这一族**不**在自己带一份：带着它就成了第二读者）。
from test_124_session_actions_are_operators import TABLE as DECLARATION_SOURCE  # noqa: E402
from test_124_session_actions_are_operators import parse_rows  # noqa: E402

SRC = os.path.join(ROOT, "src")
TESTS = HERE
#: 那一族动作的实现（这一票新建的那两处）与算子层那一条路的几个落点。
ROWS_HEADER = os.path.join(SRC, "session", "session_rows.h")
ROWS_SOURCE = os.path.join(SRC, "session", "session_rows.cpp")
#: 四个前端调算子的那几个文件（借上下文 / 跑那一条 / 收尾都在这几个里）。
FRONT_MODULES = (
    os.path.join(SRC, "cli", "embedded_python.cpp"),            # 那一处默认的实现（借 + 跑）
    os.path.join(SRC, "cli", "embedded_python_module.cpp"),     # 控制台 / 探针 / 脚本出口
    os.path.join(SRC, "gui", "session_executor.cpp"),           # 窗口里那四条路 + 菜单那一行
    os.path.join(SRC, "gui", "control_port.cpp"),               # 端口那台窗口的视图
    os.path.join(SRC, "control", "control_port_dispatch.cpp"),  # 端口那条 invoke 路
)
#: 界面层那两条算子的实现（要真窗口的那两条）。
GUEST_OPERATORS = os.path.join(SRC, "gui", "interface_layer_operators.cpp")

#: 字符串门那一族：接口 / 答案结构 / 两侧实现类 / 参数收集 / 前置判定 / 名字分派 / 那两份注入。
#: 它们一个都不许回来（"有哪几条会话操作"只剩声明表那一处）。
GATE_SYMBOLS = (
    "SessionActions", "SessionActionAnswer", "SessionActionHost", "WindowSessionActions",
    "SessionCaller", "session_action_host", "session_actions", "session_action_refusal",
    "run_session_action", "use_the_session_actions", "fold_line",
)
GATE_PATTERN = re.compile(r"(?<![A-Za-z0-9_])(" + "|".join(GATE_SYMBOLS) + r")(?![A-Za-z0-9_])")
#: 判据模块自己的名字里带着这一族的一个词（"会话动作"那一族的名字就是那一份判据读的表的那一族）。
#: 它是**判据的名字**，不是产品里的一处符号，所以扫之前把这一串挖掉 —— 而它是**唯一**的例外：
#: 别的任何一个命中都点名。反证喂的是那一族真正的符号名，所以这条挖除不能把判据变成空转。
MODULE_NAME = "test_124_session_actions_are_operators"
#: 这一族的实现里不许再有的那几样（自己收参数 / 自己解析 / 自己拼拒绝答案）。
OWN_PARSING = ("collect(", "value_of(", "refused(", "parse_int", "parse_double")

SOURCE_SUFFIXES = (".cpp", ".h")
#: "跑一条算子"那一条路的记号：它只许出现在一处（借上下文 + 那一处 call_operator）。
THE_ONE_WAY = "Way::Invoke"
#: 窗口自己的那两件杂务（跑之前 / 跑完），以及抓窗口那一套。
BEFORE_THE_RUN = "sync_viewport_size()"
AFTER_THE_RUN = "sync_resident_beat()"
HAND_THE_SESSION_OVER = "show_the_session_now()"
PUMP_THE_EVENTS = "processEvents("
PAY_THE_NAMING = "the_naming_is_paid()"
#: 那一行实现的符号（表里最后一格）与它在头 / 源里那两处。
ROW_SYMBOL = re.compile(r"k[A-Za-z0-9_]*Row")
ROW_DECLARED = re.compile(r"extern const SessionDeclImpl (k[A-Za-z0-9_]*Row);")
ROW_DEFINED = re.compile(r"const SessionDeclImpl (k[A-Za-z0-9_]*Row)\{")


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def sources(root):
    """root 下面每一个源文件 -> {相对路径: 正文}（按路径排序，读数稳定）。"""
    found = {}
    for base, _dirs, names in os.walk(root):
        for name in sorted(names):
            if not name.endswith(SOURCE_SUFFIXES):
                continue
            path = os.path.join(base, name)
            found[os.path.relpath(path, ROOT).replace(os.sep, "/")] = read(path)
    return found


def gate_problems(corpus):
    """那一族符号还在不在？空 = 一处都没有。空语料另算红（它什么都没判）。"""
    problems = []
    if not corpus:
        return ["not one source file was read: this criterion judged an empty set"]
    for path in sorted(corpus):
        for number, line in enumerate(corpus[path].splitlines(), start=1):
            line = line.replace(MODULE_NAME, "")
            for match in GATE_PATTERN.finditer(line):
                problems.append("%s:%d: the string gate's symbol %r is still here (%s)"
                                % (path, number, match.group(1), line.strip()[:120]))
    return problems


def own_parsing_problems(texts):
    """这一族的实现里有没有自己的收参数 / 解析？texts = {路径: 正文}。空语料另算红。"""
    problems = []
    if not texts:
        return ["not one implementation file was read: this criterion judged an empty set"]
    for path in sorted(texts):
        for number, line in enumerate(texts[path].splitlines(), start=1):
            for token in OWN_PARSING:
                if token in line:
                    problems.append("%s:%d: this family parses a parameter value itself (%r): the value"
                                    " comes from the framework's declaration, in one place only (%s)"
                                    % (path, number, token, line.strip()[:120]))
    return problems


def row_implementation_problems(rows, header_text, source_text):
    """每一行 = 声明 + 实现（两向）。rows 是 parse_rows 交出来的那一份。空表另算红。"""
    problems = []
    if not rows:
        return ["not one row was read out of the declaration table: this criterion judged an empty set"]
    declared = set(ROW_DECLARED.findall(header_text))
    defined = set(ROW_DEFINED.findall(source_text))
    wanted = set()
    for row in rows:
        symbol = row.get("impl") or ""
        if not ROW_SYMBOL.fullmatch(symbol):
            problems.append("the row %r names no implementation symbol as its last cell (%r), so a row"
                            " can be added without anything saying what it does"
                            % (row["name"], symbol))
            continue
        wanted.add(symbol)
    for symbol in sorted(wanted - declared):
        problems.append("src/session/session_rows.h: the row implementation %s is used by the"
                        " declaration table and declared nowhere in the header" % symbol)
    for symbol in sorted(declared - wanted):
        problems.append("src/session/session_rows.h: %s is declared as a row implementation and no row"
                        " of the declaration table names it (a row was renamed or dropped)" % symbol)
    for symbol in sorted(wanted - defined):
        problems.append("src/session/session_rows.cpp: the row implementation %s has no definition"
                        " there (the row says what it does and nothing does it)" % symbol)
    for symbol in sorted(defined - wanted):
        problems.append("src/session/session_rows.cpp: %s is defined and no row names it" % symbol)
    if len(defined) != len(ROW_DEFINED.findall(source_text)):
        problems.append("src/session/session_rows.cpp: an implementation symbol is defined twice")
    return problems


def lines_with(text, token):
    return [number for number, line in enumerate(text.splitlines(), start=1) if token in line]


def chore_problems(fronts, guest_text):
    """窗口自己的那几件杂务只在一处：{路径: 正文} 是那几个前端模块。空语料另算红。"""
    problems = []
    if not fronts:
        return ["not one front module was read: this criterion judged an empty set"]
    hits = [(path, lines_with(text, THE_ONE_WAY)) for path, text in sorted(fronts.items())]
    hits = [(path, at) for path, at in hits if at]
    if len(hits) != 1:
        problems.append("the one way an operator is invoked shows up in %d place(s): %r (it must be"
                        " exactly one: borrowing the context and the one call_operator call)"
                        % (len(hits), hits))
    for token, what in ((BEFORE_THE_RUN, "the pixels are handed over before the run"),
                        (AFTER_THE_RUN, "the resident beat is asked again after the run")):
        found = [(path, lines_with(text, token)) for path, text in sorted(fronts.items())]
        found = [(path, at) for path, at in found if at]
        if len(found) != 1:
            problems.append("%s in %d place(s) of the front modules: %r (exactly one: the window's own"
                            " chores are asked next to that one way)" % (what, len(found), found))
    #   抓窗口那一套：先把会话交给窗口、抽一遍事件、把"这一段点了名"那一位付掉 —— 只在界面层那一条
    #   算子的实现里（它自己就是那个窗口，所以它当场交付）。
    for token in (HAND_THE_SESSION_OVER, PUMP_THE_EVENTS, PAY_THE_NAMING):
        at = lines_with(guest_text, token)
        if len(at) != 1:
            problems.append("%s appears %d time(s) in src/gui/interface_layer_operators.cpp (%r): the"
                            " screenshot's own handover is one place" % (token, len(at), at))
    return problems

class TheStringGateIsGoneTest(unittest.TestCase):
    """那一族符号在 src/ 与 tests/ 里一次都不出现。"""

    @classmethod
    def setUpClass(cls):
        cls.corpus = dict(sources(SRC))
        cls.corpus.update(sources(TESTS))
        print("[T145] source files read: %d" % len(cls.corpus))

    def test_no_symbol_of_that_family_survives(self):
        self.assertEqual(gate_problems(self.corpus), [])

    def test_a_reappearing_symbol_is_named_with_its_file_and_line(self):
        #   反证：把那一族的一个名字放回一份语料里 ⇒ 必须红并点名那个文件与那一行。
        self.assertEqual(gate_problems(self.corpus), [], "the control group is red to begin with")
        doctored = dict(self.corpus)
        doctored["src/session/pretend.cpp"] = "// a" + chr(10) + "auto x = SessionActionAnswer{};" + chr(10)
        problems = gate_problems(doctored)
        self.assertTrue(problems, "a re-grown string gate went green")
        self.assertIn("src/session/pretend.cpp:2", " ".join(problems))

    def test_an_empty_corpus_turns_it_red(self):
        self.assertTrue(gate_problems({}), "an empty scan went green: then this criterion judged nothing")

    def test_the_implementation_parses_no_parameter_itself(self):
        texts = {path: read(path) for path in (ROWS_SOURCE, DECLARATION_SOURCE)}
        self.assertEqual(own_parsing_problems(texts), [])

    def test_a_second_parser_is_named(self):
        #   反证：把一段自己的解析塞进那一份实现 ⇒ 必须红并点名。
        texts = {ROWS_SOURCE: read(ROWS_SOURCE) + chr(10) + "bool parse_int(const std::string& text,"
                                                                 " int* out);" + chr(10)}
        problems = own_parsing_problems(texts)
        self.assertTrue(problems, "a second parser in this family went green")
        self.assertIn("parse_int", " ".join(problems))

    def test_an_empty_implementation_turns_it_red(self):
        self.assertTrue(own_parsing_problems({}),
                        "an empty implementation scan went green: then this criterion judged nothing")


class EveryRowCarriesItsImplementationTest(unittest.TestCase):
    """声明表每一行最后一格是它的实现；那个符号在头里声明一次、在源里定义一次（两向）。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = parse_rows()
        cls.header = read(ROWS_HEADER)
        cls.source = read(ROWS_SOURCE)
        print("[T145] rows: %d, row implementations defined: %d"
              % (len(cls.rows), len(set(ROW_DEFINED.findall(cls.source)))))

    def test_every_row_has_its_two_cells(self):
        self.assertEqual(row_implementation_problems(self.rows, self.header, self.source), [])

    def test_a_row_whose_implementation_is_gone_is_named(self):
        #   反证：把某一行那个符号的定义摘掉 ⇒ 必须红并点名那一行。
        self.assertEqual(row_implementation_problems(self.rows, self.header, self.source), [],
                         "the control group is red to begin with")
        victim = self.rows[0]["impl"]
        stripped = self.source.replace("const SessionDeclImpl %s{" % victim,
                                       "const SessionDeclImpl not_%s{" % victim)
        problems = row_implementation_problems(self.rows, self.header, stripped)
        self.assertTrue(problems, "a row with no implementation went green")
        self.assertIn(victim, " ".join(problems))

    def test_a_row_with_no_implementation_cell_is_named(self):
        #   反证：把某一行的实现那一格写成空 ⇒ 必须红并点名那一行。
        rows = [dict(row) for row in self.rows]
        rows[0]["impl"] = ""
        problems = row_implementation_problems(rows, self.header, self.source)
        self.assertTrue(problems, "a row with no implementation cell went green")
        self.assertIn(rows[0]["name"], " ".join(problems))

    def test_an_empty_table_turns_it_red(self):
        self.assertTrue(row_implementation_problems([], self.header, self.source),
                        "an empty declaration table went green: then this criterion judged nothing")


class TheWindowChoresLiveInOnePlaceTest(unittest.TestCase):
    """四个前端调算子的那一条路只有一处，而窗口自己的杂务就挨着它。"""

    @classmethod
    def setUpClass(cls):
        cls.fronts = {path: read(path) for path in FRONT_MODULES}
        cls.guest = read(GUEST_OPERATORS)
        print("[T145] front modules: %d" % len(cls.fronts))

    def test_the_chores_are_in_exactly_one_place(self):
        self.assertEqual(chore_problems(self.fronts, self.guest), [])

    def test_a_second_copy_of_a_chore_is_named(self):
        #   反证：把那两件杂务各抄一份到另一个前端模块里 ⇒ 必须红并点名。
        self.assertEqual(chore_problems(self.fronts, self.guest), [],
                         "the control group is red to begin with")
        fronts = dict(self.fronts)
        fronts[FRONT_MODULES[1]] = (fronts[FRONT_MODULES[1]]
                                    + chr(10) + "void extra() { window->sync_viewport_size();"
                                      " window->sync_resident_beat(); }" + chr(10))
        problems = chore_problems(fronts, self.guest)
        self.assertTrue(problems, "a second copy of the window's chores went green")
        self.assertIn(os.path.basename(FRONT_MODULES[1]), " ".join(problems))

    def test_a_second_way_to_invoke_is_named(self):
        #   反证：把那一处调算子抄第二份 ⇒ 必须红并点名"有几处"。
        fronts = dict(self.fronts)
        fronts[FRONT_MODULES[2]] = fronts[FRONT_MODULES[2]] + chr(10) + \
            "auto again = call_operator(name, params, out, Way::Invoke, context, problem);" + chr(10)
        problems = chore_problems(fronts, self.guest)
        self.assertTrue(problems, "a second way to invoke an operator went green")
        self.assertIn("one way an operator is invoked", " ".join(problems))

    def test_an_empty_front_set_turns_it_red(self):
        self.assertTrue(chore_problems({}, self.guest),
                        "an empty front set went green: then this criterion judged nothing")


if __name__ == "__main__":
    unittest.main()
