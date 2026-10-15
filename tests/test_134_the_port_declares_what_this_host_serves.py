#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**两次**：一次 `mmdm_gui --api-json` —— 它不建窗口，但它是一次
#   mmdm_gui.exe 的进程启动；一次离屏窗口 + 它的控制端口），所以它在 tests/run_all_collect.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算 —— 那次冷启数是 worker 数出来的（数在 subprocess.Popen
#   那条缝上），不是按耗时估的。没有界面层那一台宿主与命令行那一份出口都只起 mmdm.exe，不进这笔预算。
"""一台宿主能收什么，由它自己那一侧声明：机读出口报**两份表**，端口状态报出它服务哪些请求（票 04）。

判的是**行为与集合**，不判措辞：

* **两份表**：出口里 `control_port.ops` 是**算子层那一半**（每个前端都有），`control_port_interface.ops`
  是**界面层那一半**（哪几条请求是这一层加的、每条带哪一块）。两半**不相交**，合起来才是这台宿主服务
  哪些请求。没有界面层的前端里第二张表**整个缺席** —— 缺席就是"没有这一层"，不是一张空表（空表说的是
  另一件事，所以它被点名）。
* **信封的块词汇**（`control_port.blocks`）是**共享**的那一半：一份答案在固定那几格之外还可能带哪几块
  读数、每块的形状报在哪张表里 —— 两份出口里逐条相同（"这个协议的信封能带哪几块"是线那一侧的事实），
  而每一条指向的那张形状表在同一份出口里真的在、真的非空。它是"线那一侧的字汇"，**不是**"这台宿主收了
  什么"：后者由 op 表说（所以没有界面层的宿主上那份词汇照旧在，而那几条**请求**不在表里）。
* **同一处来源**：端口状态报出的那一格（`status.ops`）与那两份表**双向**逐条对账：名字集合、条数
  （不重复）、每一条都在对方那里。它是端口自己的账，而派发用的是同一张表。
* **没有界面层的那台宿主上，那一层那几条请求不在表里**：问它们得到的是"没有这条请求"那句**具名
  拒绝**（判出来的：rc=2、refused=true、点名那条 op、并报出这台宿主真的服务哪些）—— 不是空值、
  不是沉默的默认、也不是"在但拒绝"。同一台宿主上 `run_script` 走的是另一条路（跑脚本那一半是共享
  的，它在表里、而且真的跑），两种结局在这一模块里分得开。
* **有界面层的那台宿主上它们照旧答得出**：那几条**按需**的请求各答出**它自己那一块**，而普通答案里
  那些块一格都不带（读它们要钱，所以只有点名的那一条带）。
* **反证成对**（每条都点名判什么 / 期望什么 / 实际拿到什么，而且与正控共用同一个判定函数）：第二张表
  被换成一张空表 / 少了 / 多了 / 那一格里多一条少一条名字 ⇒ 同一个判定必须红并点名是哪一处。

读数只来自这一跑自己交出来的东西（两份出口的字节、两条真宿主的答案），不读源码。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_59_window_wiring import run_raw as run_gui   # noqa: E402 —— 窗口那条路的启动器只有这一份
from test_92_control_port import Port, set_problems    # noqa: E402 —— 起离屏窗口 + 控制端口那个既有
#   harness，以及那条两向集合判定（不在这里抄第二份）
from test_133_the_first_windowless_host import a_running_host, run_mmdm   # noqa: E402 —— 后台宿主那条路

import tmp_root    # noqa: E402

TMP = tmp_root.tmp_dir("t134-port-declares")

#: 端口状态那一格的名字：**本宿主服务哪些请求**（一列 op 名）。
SERVES_CELL = "ops"
#: 出口里那两份表：算子层那一半与界面层那一半。
OPERATOR_TABLE = "control_port"
INTERFACE_TABLE = "control_port_interface"
#: 算子层那一半那几条（每一个宿主都有；phases 是这一半里答一块读数的那一条），以及界面层那一半
#: 那两条（每条带它自己那一块）。
SHARED_OPS = ("status", "run_operator", "run_script", "phases", "kill", "quit")
INTERFACE_BLOCKS = (("widgets", "widgets"), ("window", "window"))
#: 信封的块词汇那三块（两半各有一条请求带它们：phases 在共享那一半，widgets / window 在界面层）。
BLOCK_VOCABULARY = ("widgets", "phases", "window")


def fold(text, limit=600):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def op_rows(payload, key):
    """出口里那一张 op 表 -> 那几行（不是列表 -> 空）。"""
    table = (payload or {}).get(key)
    rows = table.get("ops") if isinstance(table, dict) else None
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def declared_served(payload):
    """两份表合起来的名字（顺序 = 出口报出来的顺序：算子层那一半，再接上界面层那一半）。"""
    return ([row.get("op") for row in op_rows(payload, OPERATOR_TABLE)] +
            [row.get("op") for row in op_rows(payload, INTERFACE_TABLE)])

def table_problems(payload, want_interface, front_end):
    """两份表对着**这一个前端**应有的形状。空 = 一致。

    `want_interface` 说的是"这个前端有没有界面层"—— 那是**这个前端**的事实，所以同一个判定函数喂给
    两份出口必须给出两个不同的结论（反证臂就是拿另一份去喂它）。
    """
    problems = []
    if OPERATOR_TABLE not in (payload or {}):
        problems.append("%s: the exit reports no %s table at all (%r)"
                        % (front_end, OPERATOR_TABLE, sorted(payload or {})))
    shared = [row.get("op") for row in op_rows(payload, OPERATOR_TABLE)]
    if not shared:
        problems.append("%s: the operator layer's op table is empty (this port would serve nothing)"
                        % front_end)
    present = INTERFACE_TABLE in (payload or {})
    if want_interface and not present:
        problems.append("%s: the exit reports no %s table, and this front end has an interface layer:"
                        " its half of the table has to be there (a missing table is not an empty one)"
                        % (front_end, INTERFACE_TABLE))
    if present and not want_interface:
        problems.append("%s: the exit reports a %s table although this front end has no interface layer:"
                        " absence is 'there is no such layer', not an empty table"
                        % (front_end, INTERFACE_TABLE))
    interface = [row.get("op") for row in op_rows(payload, INTERFACE_TABLE)]
    if present and not interface:
        problems.append("%s: the %s table is there but empty: that says 'this layer adds nothing',"
                        " which is not the same as 'this front end has no such layer'"
                        % (front_end, INTERFACE_TABLE))
    for row in op_rows(payload, INTERFACE_TABLE):
        block = row.get("block")
        if not isinstance(block, str) or not block.strip():
            problems.append("%s: %s names no block for %r (every request of that half answers with one)"
                            % (front_end, INTERFACE_TABLE, row.get("op")))
    for name in interface:
        if name in shared:
            problems.append("%s: the request %r is in both halves of the table (they have to be disjoint)"
                            % (front_end, name))
    return problems


def carried_block_problems(payload, want_interface, front_end):
    """词汇里那一块 ↔ "哪一条请求带它"。空 = 一致。

    协议那一条约定是"一条请求答一块，而且块的名字就是那条请求的名字"，所以这一处对账把一个块与
    一条请求连起来：块名要么在**算子层那一半**的 op 表里（共享那一半服务它：今天是 phases），要么
    在**界面层**那一张里（那里的每一行还写着它带哪一块，逐条要相等）。

    一个前端**没有**界面层的时候，界面层那两条请求连一行都没有（那一张表整个缺席）—— 于是带那两块
    的请求在这份出口里根本不存在，而块词汇照旧在（它是线那一侧的字汇）。那种形状下这里判的是：
    那些块**没有被当成这台宿主的一条请求**报出来（多报一条 = 红）。
    """
    problems = []
    block = (payload or {}).get(OPERATOR_TABLE)
    rows = block.get("blocks") if isinstance(block, dict) else None
    shared = [entry.get("op") for entry in op_rows(payload, OPERATOR_TABLE)]
    interface = [entry.get("op") for entry in op_rows(payload, INTERFACE_TABLE)]
    for row in rows if isinstance(rows, list) else []:
        name = row.get("name") if isinstance(row, dict) else None
        if name in shared:
            continue
        if not want_interface:
            if name in interface:
                problems.append("%s: %r is carried by the interface layer's table, and this front end"
                                " reports that table although it has no such layer: %r"
                                % (front_end, name, interface))
            continue
        if name not in interface:
            problems.append("%s: the block vocabulary declares %r and no request of either half carries"
                            " it: %r" % (front_end, name, declared_served(payload)))
            continue
        declared = [entry.get("block") for entry in op_rows(payload, INTERFACE_TABLE)
                    if entry.get("op") == name]
        if declared != [name]:
            problems.append("%s: the request %r says it answers with %r, and the block it is named by is"
                            " %r" % (front_end, name, declared, name))
    return problems


def served_problems(served, payload, front_end):
    """端口状态那一格 ↔ 出口那两份表：**双向**逐条对账（同一个前端、同一处来源）。空 = 一致。"""
    if not isinstance(served, list) or not served:
        return ["%s: the status answer carries no %r list (that cell is where a host says what it serves):"
                " %r" % (front_end, SERVES_CELL, served)]
    problems = []
    for name in served:
        if not isinstance(name, str) or not name.strip():
            problems.append("%s: the status answer names %r among the requests it serves"
                            % (front_end, name))
    duplicated = sorted(set(name for name in served if served.count(name) > 1))
    if duplicated:
        problems.append("%s: the status answer names %s twice" % (front_end, duplicated))
    #   两向：端口状态报了而出口没声明的、出口声明了而端口状态没报的，两头都点名。
    problems += set_problems(declared_served(payload), served,
                             "the requests this host serves (the status answer vs the exit's two tables,"
                             " %s)" % front_end)
    return problems


def vocabulary_problems(payload, want_blocks, front_end):
    """信封的**块词汇**（`control_port.blocks`）对着这一个前端应有的形状。空 = 一致。

    词汇是**共享**的那一半：两份出口里逐条相同（"这个协议的信封能带哪几块"是线那一侧的事实），
    而且每一条指的那张形状表在**同一份出口**里真的在、真的非空（块名与键名只在一处写，所以这里的
    对账就是"它们没有漂"）。它**不是**"这台宿主收了什么" —— 那一件由 op 表说。
    """
    problems = []
    rows = (payload or {}).get(OPERATOR_TABLE, {}).get("blocks") \
        if isinstance((payload or {}).get(OPERATOR_TABLE), dict) else None
    if not isinstance(rows, list) or not rows:
        return ["%s: the exit reports no block vocabulary (%r): a reader cannot tell which blocks an"
                " answer may carry" % (front_end, rows)]
    got = [row.get("name") for row in rows if isinstance(row, dict)]
    problems += set_problems(want_blocks, got, "the answer blocks this protocol's envelopes may carry")
    for row in rows:
        if not isinstance(row, dict):
            problems.append("%s: a block row is not an object: %r" % (front_end, row))
            continue
        fields = row.get("fields")
        table = (payload or {}).get(OPERATOR_TABLE, {}).get(fields)
        if fields not in (payload or {}).get(OPERATOR_TABLE, {}):
            problems.append("%s: the block vocabulary points at %r for %r, and this exit carries no such"
                            " table (the shape of a block and its name are one declaration)"
                            % (front_end, fields, row.get("name")))
        elif not isinstance(table, list) or not table:
            problems.append("%s: the shape table %r of block %r is empty: a block whose shape is not"
                            " declared is not a block this protocol can hand out"
                            % (front_end, fields, row.get("name")))
    return problems


def block_problems(op, block, answer):
    """一条**按需**的请求：它答出**它自己那一块**，而别的块一格都不带。空 = 一致。"""
    problems = []
    if answer.get("refused") or answer.get("exit_code") != 0:
        problems.append("%s was refused on a host that has an interface layer: %s"
                        % (op, fold(answer.get("refusal") or "")))
    if not isinstance(answer.get(block), dict):
        problems.append("%s did not answer with its own %r block: %s"
                        % (op, block, sorted(answer)))
    for name, _block in INTERFACE_BLOCKS:
        if name == op:
            continue
        if name in answer:
            problems.append("%s answered with the %r block too: one request answers one block"
                            % (op, name))
    return problems


def ordinary_leaves_the_blocks_out_problems(answer, label):
    """一条普通答案：那三块**一格都不带**（它们是按需的读数）。空 = 一致。"""
    problems = []
    for name, _block in INTERFACE_BLOCKS:
        if name in answer:
            problems.append("%s carries the %r block: it is an on-demand reading, so every answer that"
                            " does not ask for it leaves it out" % (label, name))
    return problems

# ============================ 两份表（机读出口） ============================


class TheExitReportsTwoTablesTest(unittest.TestCase):
    """同一个出口在两个 exe 上答的东西不同：命令行那一份只有算子层那一半，窗口那一份两张都有。"""

    @classmethod
    def setUpClass(cls):
        proc = run_mmdm("--api-json")
        if proc.returncode != 0:
            raise AssertionError("mmdm --api-json is not green (rc=%d): %s"
                                 % (proc.returncode, fold(proc.stderr)))
        cls.cli_payload = json.loads(proc.stdout)
        proc = run_gui("--api-json")
        if proc.returncode != 0:
            raise AssertionError("mmdm_gui --api-json is not green (rc=%d): %s"
                                 % (proc.returncode, fold(proc.stderr)))
        cls.gui_payload = json.loads(proc.stdout)

    def test_the_front_end_without_an_interface_layer_reports_one_table(self):
        self.assertEqual(table_problems(self.cli_payload, False, "mmdm.exe --api-json"), [],
                         "the command line's exit is not the shape of a front end without an interface"
                         " layer: %s" % sorted(self.cli_payload))
        self.assertEqual([row.get("op") for row in op_rows(self.cli_payload, OPERATOR_TABLE)],
                         list(SHARED_OPS),
                         "that exit's op table is not the operator layer's half")

    def test_the_front_end_with_an_interface_layer_reports_both(self):
        self.assertEqual(table_problems(self.gui_payload, True, "mmdm_gui.exe --api-json"), [],
                         "the window program's exit is not the shape of a front end with an interface"
                         " layer: %s" % sorted(self.gui_payload))

    def test_the_shared_half_is_the_same_one_in_both_exits(self):
        #   算子层那一半**共享**：它在两份出口里逐条相同（同一个前端有哪一层不改变这一半）。
        self.assertEqual([row.get("op") for row in op_rows(self.cli_payload, OPERATOR_TABLE)],
                         [row.get("op") for row in op_rows(self.gui_payload, OPERATOR_TABLE)],
                         "the operator layer's half is not the same table in the two exits")

    def test_the_second_table_says_which_block_every_request_of_that_layer_answers_with(self):
        rows = op_rows(self.gui_payload, INTERFACE_TABLE)
        got = tuple((str(row.get("op")), str(row.get("block"))) for row in rows)
        self.assertEqual(got, INTERFACE_BLOCKS,
                         "the interface layer's half does not name those requests with those blocks: %r"
                         " (this is what that layer declares about itself)" % (got,))

    def test_the_two_halves_are_disjoint_and_their_union_is_the_host_s_table(self):
        served = declared_served(self.gui_payload)
        self.assertEqual(sorted(served), sorted(list(SHARED_OPS) + [op for op, _b in INTERFACE_BLOCKS]),
                         "the two halves together are not this host's table: %r" % (served,))
        self.assertEqual(len(set(served)), len(served),
                         "a request is named twice in the two halves: %r" % (served,))

    def test_each_front_end_is_judged_by_its_own_half(self):
        #   反证：拿另一份出口去喂同一个判定函数 ⇒ 必须红并点名缺的是哪一半。
        problems = table_problems(self.cli_payload, True, "mmdm.exe --api-json")
        self.assertTrue(problems, "a front end without an interface layer passed the judgement for one with"
                        " it => that criterion spins on nothing")
        self.assertIn(INTERFACE_TABLE, " ".join(problems))
        problems = table_problems(self.gui_payload, False, "mmdm_gui.exe --api-json")
        self.assertTrue(problems, "a front end with an interface layer passed the judgement for one without"
                        " it => that criterion spins on nothing")
        self.assertIn(INTERFACE_TABLE, " ".join(problems))

    def test_an_empty_second_table_is_not_the_same_as_an_absent_one(self):
        #   反证：把第二张表换成一张**空表**（"有这一层，里面什么都没有"）⇒ 必须红并点名那一张表。
        empty = json.loads(json.dumps(self.gui_payload))
        empty[INTERFACE_TABLE] = {"ops": []}
        problems = table_problems(empty, True, "mmdm_gui.exe --api-json")
        self.assertTrue(problems, "an empty second table passed => 'absent' and 'empty' are not told apart")
        self.assertIn("empty", " ".join(problems))
        #   控制组：那一份干净的出口本来就是绿的（反证判的是那一处，不是别的东西）。
        self.assertEqual(table_problems(self.gui_payload, True, "mmdm_gui.exe --api-json"), [])

    def test_the_block_vocabulary_is_the_same_in_both_exits(self):
        #   信封的块词汇是**共享**的那一半：两份出口里逐条相同 —— 换一台宿主不改变"信封能带哪几块"。
        for payload, front_end in ((self.cli_payload, "mmdm.exe --api-json"),
                                   (self.gui_payload, "mmdm_gui.exe --api-json")):
            with self.subTest(front_end=front_end):
                problems = vocabulary_problems(payload, list(BLOCK_VOCABULARY), front_end)
                self.assertEqual(problems, [], "%s" % problems)
                problems = carried_block_problems(payload, front_end == "mmdm_gui.exe --api-json", front_end)
                self.assertEqual(problems, [], "%s" % problems)
        self.assertEqual((self.cli_payload[OPERATOR_TABLE] or {}).get("blocks"),
                         (self.gui_payload[OPERATOR_TABLE] or {}).get("blocks"),
                         "the block vocabulary moved between the two exits: it is the wire's, not a host's")

    def test_a_vocabulary_that_points_at_no_shape_table_is_red(self):
        #   反证：块词汇里那一条指向一张**不在这份出口里**的表 ⇒ 同一个判定必须红并点名那一块。
        broken = json.loads(json.dumps(self.gui_payload))
        broken[OPERATOR_TABLE]["blocks"][0]["fields"] = "no_such_fields"
        problems = vocabulary_problems(broken, list(BLOCK_VOCABULARY), "mmdm_gui.exe --api-json")
        self.assertTrue(problems, "a vocabulary pointing at a table that is not there passed => that"
                        " reconciliation spins on nothing")
        self.assertIn(INTERFACE_BLOCKS[0][0], " ".join(problems))

    def test_a_request_that_is_not_named_by_its_own_block_is_red(self):
        #   反证：把界面层那一条请求的 block 那一格改成一个别的名字 ⇒ 同一处对账必须红。
        broken = json.loads(json.dumps(self.gui_payload))
        broken[INTERFACE_TABLE]["ops"][0]["block"] = "phases"
        problems = carried_block_problems(broken, True, "mmdm_gui.exe --api-json")
        self.assertTrue(problems, "a request answering with somebody else's block passed => that"
                        " reconciliation spins on nothing")
        self.assertIn(INTERFACE_BLOCKS[0][0], " ".join(problems))

    def test_each_interface_request_carries_a_block_from_that_vocabulary(self):
        #   两半之间的那一处对账：界面层每一条请求说它带哪一块，那一块必须是共享词汇里报过的名字。
        vocabulary = set(row.get("name") for row in
                         (self.gui_payload[OPERATOR_TABLE] or {}).get("blocks") or [])
        for row in op_rows(self.gui_payload, INTERFACE_TABLE):
            with self.subTest(op=row.get("op")):
                self.assertIn(row.get("block"), vocabulary,
                              "the interface layer's request %r answers with %r, which the shared block"
                              " vocabulary does not declare: %r"
                              % (row.get("op"), row.get("block"), sorted(vocabulary)))

    def test_a_table_that_lost_a_row_is_red_and_names_it(self):
        short = json.loads(json.dumps(self.gui_payload))
        short[INTERFACE_TABLE]["ops"] = short[INTERFACE_TABLE]["ops"][:-1]
        problems = served_problems(declared_served(self.gui_payload), short, "mmdm_gui.exe --api-json")
        self.assertTrue(problems, "dropping one row from the second table did not turn the two-way"
                        " reconciliation red => it judges nothing")
        self.assertIn(INTERFACE_BLOCKS[-1][0], " ".join(problems))

# ============================ 没有界面层的那台宿主：那几条不在表里 ============================


class TheWindowlessHostServesTheSharedHalfOnlyTest(unittest.TestCase):
    """一台真的跑着的后台宿主：它服务哪些请求由端口状态报出，而界面层那两条不在它的表里。"""

    @classmethod
    def setUpClass(cls):
        proc = run_mmdm("--api-json")
        if proc.returncode != 0:
            raise AssertionError("mmdm --api-json is not green (rc=%d): %s"
                                 % (proc.returncode, fold(proc.stderr)))
        cls.cli_payload = json.loads(proc.stdout)
        with a_running_host() as host:
            cls.status = host.ask({"op": "status"})
            cls.ordinary = host.ask({"op": "run_operator", "operator": "version"})
            cls.refusals = dict((op, host.ask({"op": op})) for op, _block in INTERFACE_BLOCKS)
            #   共享那一半里那条**答一块读数**的请求（分相累计）：它读的是会话那一侧的账，不需要
            #   界面层 —— 这台宿主上它真的答得出来（读数里的细节住在 tests/test_133）。
            cls.phases = host.ask({"op": "phases"})
            #   对照臂：同一条**在表里**的请求在这台宿主上真的跑（那几句的句子是"没有这条请求"，而
            #   这一条有它自己的结局）—— 两种结局在这一模块里分得开。
            cls.script = host.ask({"op": "run_script", "script": "print(1)"})

    def test_the_status_names_exactly_what_the_two_tables_declare(self):
        problems = served_problems(self.status.get(SERVES_CELL), self.cli_payload,"mmdm.exe")
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_one_on_demand_request_of_the_shared_half_really_answers_here(self):
        #   共享那一半里那条按需 op 与界面层那两条走同一条路（都在组合表里），但**它不需要界面层**
        #   —— 这台没有窗口的宿主上它答得出它那一块（那几格的数住在 tests/test_133 那些判据里）。
        self.assertIs(self.phases.get("refused"), False,
                      "phases was refused on a host without an interface layer, although it reads the"
                      " session's own account and needs no view: %s"
                      % fold(self.phases.get("refusal") or self.phases.get("text") or ""))
        self.assertEqual(self.phases.get("exit_code"), 0,
                         "the phases answer is not green on this host: %r" % self.phases.get("exit_code"))
        block = self.phases.get("phases")
        self.assertIsInstance(block, dict, "the phases answer carries no block of that name: %s"
                              % fold(json.dumps(sorted(self.phases), ensure_ascii=False)))
        self.assertTrue(block, "that block is empty: %r" % (block,))

    def test_it_names_the_operator_half_and_not_the_interface_one(self):
        served = self.status.get(SERVES_CELL) or []
        for name in SHARED_OPS:
            with self.subTest(op=name):
                self.assertIn(name, served, "this host does not say it serves %r: %r" % (name, served))
        for name, _block in INTERFACE_BLOCKS:
            with self.subTest(op=name):
                self.assertNotIn(name, served,
                                 "this host says it serves %r although it has no interface layer: %r"
                                 % (name, served))

    def test_each_of_them_is_a_named_refusal_instead_of_an_empty_value(self):
        for op, answer in sorted(self.refusals.items()):
            with self.subTest(op=op):
                self.assertIs(answer.get("refused"), True,
                              "%s was not refused on this host: exit_code=%r text=%s"
                              % (op, answer.get("exit_code"), fold(answer.get("text") or "")))
                self.assertEqual(answer.get("exit_code"), 2,
                                 "%s was refused with exit_code=%r (a refusal is 2)"
                                 % (op, answer.get("exit_code")))
                sentence = answer.get("refusal") or ""
                self.assertIn(op, sentence, "the refusal line does not name %r: %s" % (op, fold(sentence)))
                self.assertIn("no request op named", sentence,
                              "%s is not refused as a request this host does not take (it is in the table"
                              " but refuses): %s" % (op, fold(sentence)))

    def test_the_refusal_reports_the_same_list_the_status_reports(self):
        #   同一处来源：那句拒绝报出的"它收哪几条"就是端口状态报出的那一格（逐条、顺序也一样）。
        served = self.status.get(SERVES_CELL) or []
        for op, answer in sorted(self.refusals.items()):
            with self.subTest(op=op):
                sentence = answer.get("refusal") or ""
                for name in served:
                    self.assertIn(name, sentence,
                                  "the refusal for %s does not report %r among the requests this host"
                                  " serves: %s" % (op, name, fold(sentence)))

    def test_a_request_that_is_in_the_table_really_runs_here(self):
        #   对照臂：run_script 在表里（上面那一格里有它），而它在这一台上**真的跑** —— 它那一句与
        #   "没有这条请求"不是同一句，所以"不在表里"这个结论有分辨力（那两条的结局不是同一件事）。
        self.assertIn("run_script", self.status.get(SERVES_CELL) or [])
        self.assertIs(self.script.get("refused"), False,
                      "run_script was refused on a host without an interface layer: %s"
                      % fold(self.script.get("refusal") or self.script.get("text") or ""))
        self.assertEqual(self.script.get("exit_code"), 0,
                         "run_script did not run on this host: %s" % fold(self.script.get("text") or ""))
        self.assertIn("1", self.script.get("text") or "",
                      "the script's own output is not in that answer: %s"
                      % fold(self.script.get("text") or ""))
        self.assertNotIn("no request op named", self.script.get("refusal") or "",
                         "run_script is answered as if it were not in the table: %s"
                         % fold(self.script.get("refusal") or ""))

    def test_a_status_that_names_a_request_this_host_does_not_serve_is_red(self):
        #   反证：把那一格与那两张表弄不同步（多报一条界面层的请求）⇒ 判定必须红并点名它。
        served = list(self.status.get(SERVES_CELL) or []) + [INTERFACE_BLOCKS[0][0]]
        problems = served_problems(served, self.cli_payload, "mmdm.exe")
        self.assertTrue(problems, "a served list with an extra name passed => that reconciliation spins on"
                        " nothing")
        self.assertIn(INTERFACE_BLOCKS[0][0], " ".join(problems))
        #   另一头：少报一条 ⇒ 同样红并点名。
        dropped = (self.status.get(SERVES_CELL) or [])[1:]
        problems = served_problems(dropped, self.cli_payload, "mmdm.exe")
        self.assertTrue(problems, "a served list missing a name passed => that reconciliation spins on nothing")
        self.assertIn(SHARED_OPS[0], " ".join(problems))

    def test_an_ordinary_answer_on_this_host_carries_none_of_the_three_blocks(self):
        self.assertTrue(self.ordinary.get("ok"), "run_operator version is not ok here: %s"
                        % fold(self.ordinary.get("refusal") or ""))
        problems = ordinary_leaves_the_blocks_out_problems(self.ordinary, "an ordinary answer")
        self.assertEqual(problems, [], "%s" % problems)
        #   控制组：它带着会话读数那一块（所以"没有那三块"不是"什么都没带"）。
        self.assertIsInstance(self.ordinary.get("state"), dict,
                              "that ordinary answer carries no state block at all: %s"
                              % fold(json.dumps(sorted(self.ordinary))))

# ============================ 有界面层的那台宿主：那几条照旧答得出 ============================


class TheWindowHostServesTheInterfaceHalfTooTest(unittest.TestCase):
    """同一份核心、另一台宿主：那几条按需的请求各答出它自己那一块，普通答案里一格都不带。"""

    @classmethod
    def setUpClass(cls):
        proc = run_gui("--api-json")
        if proc.returncode != 0:
            raise AssertionError("mmdm_gui --api-json is not green (rc=%d): %s"
                                 % (proc.returncode, fold(proc.stderr)))
        cls.gui_payload = json.loads(proc.stdout)
        cls.port = Port(label="declares")
        cls.status = cls.port.ask_json({"op": "status"})
        cls.ordinary = cls.port.ask_json({"op": "run_operator", "operator": "version"})
        cls.blocks = dict((op, cls.port.ask_json({"op": op})) for op, _block in INTERFACE_BLOCKS)

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_status_names_exactly_what_the_two_tables_declare(self):
        problems = served_problems(self.status.get(SERVES_CELL), self.gui_payload, "mmdm_gui.exe")
        self.assertEqual(problems, [], "%s" % problems)
        served = self.status.get(SERVES_CELL) or []
        for op, _block in INTERFACE_BLOCKS:
            with self.subTest(op=op):
                self.assertIn(op, served, "this window host does not say it serves %r: %r" % (op, served))

    def test_each_of_them_answers_with_its_own_block(self):
        for op, block in INTERFACE_BLOCKS:
            with self.subTest(op=op):
                problems = block_problems(op, block, self.blocks[op])
                self.assertEqual(problems, [], "%s" % problems)

    def test_the_blocks_are_real_readings_not_an_empty_object(self):
        #   控制组：那三块都真的读到了东西（空对象 = "有这一块但里面什么都没有"，那是另一件事）。
        for op, block in INTERFACE_BLOCKS:
            with self.subTest(op=op):
                body = self.blocks[op].get(block)
                self.assertIsInstance(body, dict, "%s answered with no %r block: %s"
                                      % (op, block, fold(json.dumps(sorted(self.blocks[op])))))
                self.assertTrue(body, "the %r block of %s is empty: %r" % (block, op, body))

    def test_an_ordinary_answer_on_this_host_carries_none_of_the_three_blocks(self):
        problems = ordinary_leaves_the_blocks_out_problems(self.ordinary, "an ordinary answer")
        self.assertEqual(problems, [], "%s" % problems)
        self.assertIsInstance(self.ordinary.get("state"), dict,
                              "that ordinary answer carries no state block at all: %s"
                              % fold(json.dumps(sorted(self.ordinary))))

    def test_a_reading_that_lost_its_block_is_red(self):
        #   反证：把那一块从它自己的答案里拿掉（贴成 empty 也不行 —— 那是"有这一块但里面没有"）。
        op, block = INTERFACE_BLOCKS[0]
        stripped = dict(self.blocks[op])
        stripped.pop(block, None)
        problems = block_problems(op, block, stripped)
        self.assertTrue(problems, "a reading with its own block taken out passed => that criterion spins on"
                        " nothing")
        self.assertIn(block, " ".join(problems))
        #   控制组：那一份干净的答案本来就是绿的。
        self.assertEqual(block_problems(op, block, self.blocks[op]), [])

    def test_the_counter_proof_for_the_ordinary_answer_is_red_with_a_window_block_pasted_in(self):
        #   反证：把窗口读数那一块贴进一条普通答案（"每封答案都带窗口那几格"那是搬走之前的形状）
        #   ⇒ 上面那条集合判定必须红并点名它。
        pasted = dict(self.ordinary)
        pasted["window"] = self.blocks["window"].get("window")
        problems = ordinary_leaves_the_blocks_out_problems(pasted, "an ordinary answer")
        self.assertTrue(problems, "an ordinary answer with a window block pasted in passed => that criterion"
                        " spins on nothing")
        self.assertIn("window", " ".join(problems))


if __name__ == "__main__":
    unittest.main()
