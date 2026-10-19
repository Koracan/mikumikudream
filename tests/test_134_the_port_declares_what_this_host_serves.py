#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_59_window_wiring import run_raw as run_gui   # noqa: E402
from test_92_control_port import Port, set_problems    # noqa: E402
from test_133_the_first_windowless_host import a_running_host, run_mmdm   # noqa: E402

import tmp_root    # noqa: E402

TMP = tmp_root.tmp_dir("t134-port-declares")

SERVES_CELL = "ops"
OPERATOR_TABLE = "control_port"
INTERFACE_TABLE = "control_port_interface"
SHARED_OPS = ("status", "run_operator", "run_script", "phases", "kill", "quit")
INTERFACE_BLOCKS = (("widgets", "widgets"), ("window", "window"))
BLOCK_VOCABULARY = ("widgets", "phases", "window")


def fold(text, limit=600):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def op_rows(payload, key):
    table = (payload or {}).get(key)
    rows = table.get("ops") if isinstance(table, dict) else None
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def declared_served(payload):
    return ([row.get("op") for row in op_rows(payload, OPERATOR_TABLE)] +
            [row.get("op") for row in op_rows(payload, INTERFACE_TABLE)])

def table_problems(payload, want_interface, front_end):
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
    problems += set_problems(declared_served(payload), served,
                             "the requests this host serves (the status answer vs the exit's two tables,"
                             " %s)" % front_end)
    return problems


def vocabulary_problems(payload, want_blocks, front_end):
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
    problems = []
    for name, _block in INTERFACE_BLOCKS:
        if name in answer:
            problems.append("%s carries the %r block: it is an on-demand reading, so every answer that"
                            " does not ask for it leaves it out" % (label, name))
    return problems



class TheExitReportsTwoTablesTest(unittest.TestCase):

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
        problems = table_problems(self.cli_payload, True, "mmdm.exe --api-json")
        self.assertTrue(problems, "a front end without an interface layer passed the judgement for one with"
                        " it => that criterion spins on nothing")
        self.assertIn(INTERFACE_TABLE, " ".join(problems))
        problems = table_problems(self.gui_payload, False, "mmdm_gui.exe --api-json")
        self.assertTrue(problems, "a front end with an interface layer passed the judgement for one without"
                        " it => that criterion spins on nothing")
        self.assertIn(INTERFACE_TABLE, " ".join(problems))

    def test_an_empty_second_table_is_not_the_same_as_an_absent_one(self):
        empty = json.loads(json.dumps(self.gui_payload))
        empty[INTERFACE_TABLE] = {"ops": []}
        problems = table_problems(empty, True, "mmdm_gui.exe --api-json")
        self.assertTrue(problems, "an empty second table passed => 'absent' and 'empty' are not told apart")
        self.assertIn("empty", " ".join(problems))
        self.assertEqual(table_problems(self.gui_payload, True, "mmdm_gui.exe --api-json"), [])

    def test_the_block_vocabulary_is_the_same_in_both_exits(self):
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
        broken = json.loads(json.dumps(self.gui_payload))
        broken[OPERATOR_TABLE]["blocks"][0]["fields"] = "no_such_fields"
        problems = vocabulary_problems(broken, list(BLOCK_VOCABULARY), "mmdm_gui.exe --api-json")
        self.assertTrue(problems, "a vocabulary pointing at a table that is not there passed => that"
                        " reconciliation spins on nothing")
        self.assertIn(INTERFACE_BLOCKS[0][0], " ".join(problems))

    def test_a_request_that_is_not_named_by_its_own_block_is_red(self):
        broken = json.loads(json.dumps(self.gui_payload))
        broken[INTERFACE_TABLE]["ops"][0]["block"] = "phases"
        problems = carried_block_problems(broken, True, "mmdm_gui.exe --api-json")
        self.assertTrue(problems, "a request answering with somebody else's block passed => that"
                        " reconciliation spins on nothing")
        self.assertIn(INTERFACE_BLOCKS[0][0], " ".join(problems))

    def test_each_interface_request_carries_a_block_from_that_vocabulary(self):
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





class TheWindowHostServesTheInterfaceHalfTooTest(unittest.TestCase):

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
        op, block = INTERFACE_BLOCKS[0]
        stripped = dict(self.blocks[op])
        stripped.pop(block, None)
        problems = block_problems(op, block, stripped)
        self.assertTrue(problems, "a reading with its own block taken out passed => that criterion spins on"
                        " nothing")
        self.assertIn(block, " ".join(problems))
        self.assertEqual(block_problems(op, block, self.blocks[op]), [])

    def test_the_counter_proof_for_the_ordinary_answer_is_red_with_a_window_block_pasted_in(self):
        pasted = dict(self.ordinary)
        pasted["window"] = self.blocks["window"].get("window")
        problems = ordinary_leaves_the_blocks_out_problems(pasted, "an ordinary answer")
        self.assertTrue(problems, "an ordinary answer with a window block pasted in passed => that criterion"
                        " spins on nothing")
        self.assertIn("window", " ".join(problems))


if __name__ == "__main__":
    unittest.main()
