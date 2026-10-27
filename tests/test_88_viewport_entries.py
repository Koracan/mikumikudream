#!/usr/bin/env python3
"""票 10 削过：删了12 条（11 条只做反证 + 1 条读数非空的材料臂）；留下的十二条判的是三个视口入口各自的参数表、组声明、以及按名拒绝。正控的反证今天由注入的坏法给（票面那张表），要重新立一条只做反证的用例，先答它拦住的是哪件真事。
票 12 削过：后端探针那张表从「有且仅有 backend」改成「有 backend」（只判有哪些，不判有且仅有）：产品合法给探针多问一格不再红。重新立"有且仅有"的条件：ONLY_IN_ONE 那样的名单由产品自报，而不是判据手抄。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_59_window_wiring import run_raw as run_gui  # noqa: E402
from test_14_viewport import run_cli  # noqa: E402

from test_87_gui_entries import (  # noqa: E402
    PARAM_ROW,
    PARAMS_HEADING,
    block_after,
    fold,
    read_declaration,
)
from api_json_support import entry_page_text, operator_page_text  # noqa: E402

import tmp_root

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "chain-hang.pmx")
TMP = tmp_root.tmp_dir("t88-viewport-entries")

DUMP = "viewport_dump"
RENDER = "viewport_render"
PROBE = "rhi_probe"
ENTRIES = (RENDER, PROBE)

GROUP_PARAMS = ("model", "motion", "camera", "frame", "start", "instances",
                "viewport-size", "print-vertices", "backend")

ONLY_IN_ONE = {
    (DUMP, "output"): "数据路径的产物就是那份 JSON，所以输出路径在它这里是必填的那一个",
    (DUMP, "bones"): "骨骼叠加层这一层只有数据路径需要点名：它没有选中项，所以这一层出自哪一份实例由请求说",
    (DUMP, "bones-model"): "同上：没有选中项的那条路上，叠加层属于哪一份实例是请求的实参，不是会话的一格",

    (RENDER, "shot"): "帧缓冲截图只属于真窗口渲染那一路：探针与数据路径连窗口都没有",
    (RENDER, "output"): "渲染那一路只是**顺手**把同一份数据也写出来，所以同一个名字在它这里可选",
}

BACKEND_LIST = re.compile(r"one of: (?P<names>[a-z0-9]+(?: / [a-z0-9]+)*)")
#: 一个拼错的 backend 被拒时，产品把自己接受的那一列念出来：这是那条声明的第二份产品渲染
ACCEPTED_LIST = re.compile(r"it accepts (?P<names>[a-z0-9]+(?: / [a-z0-9]+)*), and a misspelled name")
REFUSAL = re.compile(r"^\[FAIL\] (?:entry '(?P<entry>[a-z_]+)'|operator '(?P<operator>[a-z_]+)':?|(?P<bare>[a-z_]+)) (?P<rest>.*); nothing was done$")


def refused_name(match):
    return match.group("entry") or match.group("operator") or match.group("bare")
# 上界那份声明住 session/screenshot_limits.h：截图那条路与这条读数读的是同一个符号
MAX_SIDE = 16384


def declared_of(name):
    for entry, _visibility, params in read_declaration():
        if entry == name:
            return params
    raise AssertionError("the instrument prints no entry %r (the entry table it reports is the product's own)"
                         % name)


def rendered_table(entry_help):
    out = {}
    for line in block_after(entry_help, PARAMS_HEADING):
        match = PARAM_ROW.match(line)
        if match is None:
            raise AssertionError("a row of the parameter table is not a \"param ...\" row: %r" % line)
        name = match.group("name")[2:]
        rest = line[match.end("name"):].strip()
        verdict, _, help_text = rest.partition("  ")
        out[name] = (verdict, help_text.strip())
    return out


def set_problems(wanted, got, what):
    problems = []
    missing = sorted(set(wanted) - set(got))
    extra = sorted(set(got) - set(wanted))
    if missing:
        problems.append("%s: in the declaration but not rendered: %s" % (what, missing))
    if extra:
        problems.append("%s: rendered but not in the declaration: %s" % (what, extra))
    return problems


_ACCEPTED = {}


def accepted_backend_names():
    """产品自报的那一列：那条拒绝里点名的集合（与帮助页那一列是同一份声明的两次渲染）。"""
    if "names" not in _ACCEPTED:
        proc = run_gui(PROBE, "--backend", "d3d99")
        match = ACCEPTED_LIST.search(proc.stderr or "")
        if match is None:
            raise AssertionError("the refusal of a misspelled backend names no accepted column (rc=%d): %s"
                                 % (proc.returncode, fold((proc.stdout or "") + (proc.stderr or ""))))
        _ACCEPTED["names"] = [name for name in match.group("names").split(" / ")]
    return _ACCEPTED["names"]


def rendered_backend_names(help_text):
    match = BACKEND_LIST.search(help_text)
    if match is None:
        raise AssertionError("the rhi_probe help does not render \"which backends are accepted\": %s" % help_text[:2000])
    return [name for name in match.group("names").split(" / ")]


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def tmp(name):
    return os.path.join(TMP, name)


class TheRenderedTableIsTheDeclaredOneTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.tables = {}
        for name in ENTRIES:
            proc = run_gui("--help", name)
            if proc.returncode != 0:
                raise AssertionError("--help %s must render: %s" % (name, fold(proc.stdout + proc.stderr)))
            cls.tables[name] = rendered_table(entry_page_text(proc, name, declared_of(name)))

    def test_every_entry_renders_exactly_what_it_declares(self):
        for name in ENTRIES:
            with self.subTest(entry=name):
                problems = set_problems(declared_of(name), self.tables[name], "the parameter table of entry %r" % name)
                self.assertEqual(problems, [], "%s" % problems)

    def test_the_reading_is_not_vacuous(self):
        for name in ENTRIES:
            with self.subTest(entry=name):
                self.assertTrue(self.tables[name],
                                "entry %r rendered an empty parameter table, so this verdict would be vacuous" % name)
        self.assertIn("backend", self.tables[PROBE],
                      "the backend probe renders no --backend row at all: %r" % sorted(self.tables[PROBE]))

class TheViewportParamGroupIsOneDeclarationTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.dump = rendered_table(operator_page_text(run_cli("--help", DUMP), DUMP))
        cls.render = rendered_table(entry_page_text(run_gui("--help", RENDER), RENDER, declared_of(RENDER)))

    @staticmethod
    def state(row):
        return (row[1] or "").split(" ")[0] if row else ""

    def group_problems(self, dump, render):
        problems = []
        for name in GROUP_PARAMS:
            if name not in dump:
                problems.append("group parameter %s is not in the declaration of the reading %r" % (name, DUMP))
            if name not in render:
                problems.append("group parameter %s is not in the declaration of entry %r" % (name, RENDER))
            if name in dump and name in render and self.state(dump[name]) != self.state(render[name]):
                problems.append("group parameter %s is %r on one face and %r on the other (one name, one meaning: the shared"
                                " declaration carries no requiredness): %r vs %r"
                                % (name, self.state(dump[name]), self.state(render[name]), dump[name], render[name]))
        for owner, table in ((DUMP, dump), (RENDER, render)):
            for name in sorted(set(table) - set(GROUP_PARAMS)):
                if (owner, name) not in ONLY_IN_ONE:
                    problems.append("parameter %s of %r is not in the group and has no reason (either put it into GROUP_PARAMS"
                                    " with a reason, or into ONLY_IN_ONE)" % (name, owner))
        return problems

    def test_the_group_is_one_declaration_on_both_faces(self):
        problems = self.group_problems(self.dump, self.render)
        self.assertEqual(problems, [], "the group is not one declaration: %s" % problems)

class TheBackendNameSetIsTheOneTheProductNamesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.help = run_gui("--help", PROBE)
        cls.text = entry_page_text(cls.help, PROBE, declared_of(PROBE))
        cls.accepted = accepted_backend_names()

    def test_the_help_renders_exactly_the_accepted_set(self):
        self.assertEqual(self.help.returncode, 0, fold(self.help.stdout + self.help.stderr))
        rendered = rendered_backend_names(self.text)
        problems = set_problems(self.accepted, rendered,
                                "the column the rhi_probe help renders against the one its refusal names")
        self.assertEqual(problems, [], "%s" % problems)

    def test_every_accepted_name_is_accepted_and_a_misspelling_is_refused(self):
        os.makedirs(TMP, exist_ok=True)
        for name in self.accepted:
            with self.subTest(backend=name):
                proc = run_gui(PROBE, "--backend", name)
                self.assertNotEqual(proc.returncode, 2,
                                    "%r from the accepted set was refused as a usage error: %s"
                                    % (name, fold(proc.stdout + proc.stderr)))
        refused = run_gui(PROBE, "--backend", "d3d99")
        blob = fold(refused.stdout + refused.stderr)
        self.assertEqual(refused.returncode, 2, blob)
        self.assertIn("d3d99", blob, "the refusal must name the misspelled backend: %s" % blob)
        for name in self.accepted:
            self.assertIn(name, blob, "the refusal must list the accepted column (a misspelled name must not be guessed as the default): %s" % blob)
        self.assertEqual(refused.stdout, "",
                         "the refusal must have done nothing: stdout must not hold half a screen\n%s" % refused.stdout)

class TheBackendProbeRefusesRenderOnlyParametersTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_the_probe_alone_still_runs(self):
        proc = run_gui(PROBE)
        self.assertNotEqual(proc.returncode, 2, "the backend probe itself must be callable: %s"
                            % fold(proc.stdout + proc.stderr))
        self.assertNotIn("[FAIL]", proc.stdout, fold(proc.stdout + proc.stderr))

    def test_a_render_only_parameter_is_refused_by_name(self):
        for parameter, value, product in (("shot", tmp("probe-shot.png"), True),
                                          ("model", MODEL, False),
                                          ("output", tmp("probe-output.json"), True),
                                          ("print-vertices", "1", False),
                                          ("viewport-size", "1280x800", False)):
            with self.subTest(parameter=parameter):
                if product:
                    rm(value)
                proc = run_gui(PROBE, "--" + parameter, value)
                blob = fold(proc.stdout + proc.stderr)
                self.assertEqual(proc.returncode, 2,
                                 "the backend probe accepted the parameter %r that it does not declare: %s" % (parameter, blob))
                self.assertIn(parameter, blob, "the refusal must name that parameter: %s" % blob)
                self.assertEqual(proc.stdout, "",
                                 "the refusal must have done nothing: stdout must not hold half a screen\n%s" % proc.stdout)
                if product:
                    self.assertFalse(os.path.exists(value),
                                     "the refused run left a product behind: %s" % value)

    def test_the_refusal_says_which_entry_refused_and_that_nothing_was_done(self):
        proc = run_gui(PROBE, "--shot", tmp("probe-shot-2.png"))
        blob = (proc.stderr or "").strip().splitlines()[-1] if proc.stderr else ""
        match = REFUSAL.match(blob)
        self.assertIsNotNone(match, "the refusal text is not the entry-shaped sentence (names the entry, says why, did nothing): %r" % blob)
        self.assertEqual(refused_name(match), PROBE, blob)
        self.assertIn("--shot", blob, blob)

class TheReadingsRefusalsAreItsOwnTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def refusal_of(self, proc):
        return (proc.stderr or "").strip().splitlines()[-1] if proc.stderr else ""

    def test_the_text_is_the_operator_shaped_one(self):
        proc = run_cli(DUMP, "--output", tmp("no-model-2.json"))
        blob = self.refusal_of(proc)
        match = REFUSAL.match(blob)
        self.assertIsNotNone(match, "the text is not the reading's own refusal (names the reading, says why, did nothing): %r" % blob)
        self.assertEqual(refused_name(match), DUMP, blob)
        self.assertIn("--model", blob, blob)

    def test_a_value_the_reading_cannot_use_is_refused_in_the_same_shape(self):
        cases = ((["--frame", "x"], "not-a-number"),
                 (["--start", "-1"], "negative-start"),
                 (["--start", "4", "--frame", "3"], "frame-before-start"),
                 (["--print-vertices", "-1"], "negative-print"),
                 (["--viewport-size", "0x800"], "zero-side"))
        for argv, tag in cases:
            with self.subTest(case=tag):
                product = tmp("bad-value-%s.json" % tag)
                rm(product)
                proc = run_cli(*([DUMP] + argv + ["--output", product, "--model", MODEL]))
                blob = self.refusal_of(proc)
                match = REFUSAL.match(blob)
                self.assertIsNotNone(match, "an illegal value must be refused by name in the reading's own shape too: %r" % blob)
                self.assertEqual(refused_name(match), DUMP, blob)
                self.assertEqual(proc.returncode, 2, blob)
                self.assertFalse(os.path.exists(product), "the refused run left a product behind: %s" % product)

    def test_the_upper_bound_is_the_one_the_picture_path_has(self):
        widest = tmp("widest.json")
        over = tmp("over.json")
        for value in (widest, over):
            rm(value)
        at_the_bound = run_cli(DUMP, "--output", widest, "--model", MODEL,
                               "--viewport-size", "%dx800" % MAX_SIDE)
        self.assertEqual(at_the_bound.returncode, 0,
                         "the widest side this build allocates (%d) is refused by the reading: %s"
                         % (MAX_SIDE, fold(at_the_bound.stdout + at_the_bound.stderr)))
        self.assertTrue(os.path.isfile(widest), "a size at the bound produced no product")
        beyond = run_cli(DUMP, "--output", over, "--model", MODEL,
                         "--viewport-size", "%dx800" % (MAX_SIDE + 1))
        blob = fold(beyond.stdout + beyond.stderr)
        self.assertEqual(beyond.returncode, 2,
                         "one pixel past the picture's own bound was accepted by the reading (the reading and the"
                         " screenshot path would answer two different things about one size): %s" % blob)
        self.assertIn(str(MAX_SIDE), blob, "the refusal has to name that bound: %s" % blob)
        self.assertFalse(os.path.exists(over), "the refused run left a product behind: %s" % over)

    def test_giving_a_model_runs(self):
        product = tmp("with-model.json")
        rm(product)
        proc = run_cli(DUMP, "--output", product, "--model", MODEL)
        self.assertEqual(proc.returncode, 0, fold(proc.stdout + proc.stderr))
        self.assertTrue(os.path.isfile(product), "a model was given but no product was written: %s" % fold(proc.stdout))


if __name__ == "__main__":
    unittest.main(verbosity=2)
