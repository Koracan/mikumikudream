#!/usr/bin/env python3
"""视口这一族在窗口这个程序里的两条入口（真窗口渲染 / 后端探针）、那条数据路径的**读数**（命令行
那个程序的内部算子 viewport_dump）与后端名。

判的是**行为与集合**，不判措辞：

* 每条入口各自渲染出的参数名集合 == 声明表（src/gui/entries.cpp）里那个入口的集合，双向。
* 会话来源 + 视口那一组参数在**两个面**上（数据路径那条读数 = 算子 viewport_dump，真窗口渲染那条
  入口）指**同一份声明**（src/gui/param_groups.cpp）：那一组的名字在两个面上都在，两个面上多出来
  的每一个参数都写清了它为什么只在一个面上。**那句话**不必逐字相同 —— 每个面各写自己那句说明是
  这一族的规矩（声明管名字、必填与吃不吃值）；「组内那句逐字相同」由 tests/test_89 在入口之间判。
* 后端名的接受集合 == 代码里那一份名单（读那份字面量现在住的地方 session/viewport_backends.cpp：
  它从界面层搬到了会话库，因为读它的还有算子层那条读数，而命令行那个程序不链界面层 —— 一处事实一处来源）；
  写错的名字点名 + rc=2，且**不许**静默退化成默认后端。
* 「视口需要模型」这条判决保持，文本按**算子那句拒绝**（点名这条读数、什么都没做）；同一个界
  （--viewport-size 的上界）在读数与截图那条路上是同一个结论。
* 反证：给后端探针入口喂一个只属于真窗口渲染的参数 ⇒ 点名拒绝（rc=2、stdout 空、无产物）。
  每条守护都配一条反证：把被守护的那一样动一下，同一个判定必须红并点名。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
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
#   读一页帮助**先问它成形了没有**（唯一实现住在 tests/api_json_support.py）：短了一截的读数在那一步
#   具名抛出，于是本模块读到的「少了一行」只可能是产品。
from api_json_support import entry_page_text, operator_page_text  # noqa: E402

import tmp_root

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "chain-hang.pmx")
TMP = tmp_root.tmp_dir("t88-viewport-entries")
DECLARATION = os.path.join(ROOT, "src", "gui", "entries.cpp")
RHI_SOURCE = os.path.join(ROOT, "src", "session", "viewport_backends.cpp")

#   数据路径那条**读数**是命令行那个程序的内部算子（本文件按名字点它）；窗口这个程序里剩下两条**入口**。
DUMP = "viewport_dump"
RENDER = "viewport_render"
PROBE = "rhi_probe"
ENTRIES = (RENDER, PROBE)

#   会话来源 + 视口 + 后端：这一组由两个入口**共享**，所以它在一个入口里的缺席、在两个入口里
#   不一样的句子，都要红。哪些参数属于这一组由判据写明（这是判据自己的期望值，不是第二份声明）。
GROUP_PARAMS = ("model", "motion", "camera", "frame", "start", "instances",
                "viewport-size", "print-vertices", "backend")

#   不在参数组里的参数，逐条写清它为什么不属于参数组（多出来的每一条都要有理由）。
ONLY_IN_ONE = {
    (DUMP, "output"): "数据路径的产物就是那份 JSON，所以输出路径在它这里是必填的那一个",
    (RENDER, "shot"): "帧缓冲截图只属于真窗口渲染那一路：探针与数据路径连窗口都没有",
    (RENDER, "output"): "渲染那一路只是**顺手**把同一份数据也写出来，所以同一个名字在它这里可选",
}

#   后端名那一列在帮助里长什么样：它由 rhi_names() 渲染，不是手抄的名单。
BACKEND_LIST = re.compile(r"one of: (?P<names>[a-z0-9]+(?: / [a-z0-9]+)*)")
RHI_NAMES = re.compile(r'static const std::vector<std::string> names = \{(?P<body>[^}]*)\};')
#   拒绝那一句话的三种写法：窗口那个程序的入口那句（entry '<名>'）、命令行那个程序的取值那一层
#   （operator '<名>': refusing: …）与算子自己那句（'<名>' …）。三者都点名"谁拒绝了你"、都以
#   「什么都没做」收尾 —— 判据读的就是这两样，不是措辞。
REFUSAL = re.compile(r"^\[FAIL\] (?:entry '(?P<entry>[a-z_]+)'|operator '(?P<operator>[a-z_]+)':?|(?P<bare>[a-z_]+)) (?P<rest>.*); nothing was done$")


def refused_name(match):
    """那一句话点的是谁（三种写法里第一个真的落到名字上的那一格）。"""
    return match.group("entry") or match.group("operator") or match.group("bare")
#   --viewport-size 的上界：它是**截图**那条路的界（一张图要分配多少像素），而这条读数报的是同一族
#   像素，所以它对同一个尺寸给同一个结论（那一份声明住 session/screenshot_limits.h，两层的读者
#   读的是同一个符号）。
MAX_SIDE = 16384


def declared_of(name):
    for entry, _visibility, params in read_declaration():
        if entry == name:
            return params
    raise AssertionError("entry %r is not in the declaration table" % name)


def rendered_table(entry_help):
    """{参数名: (required/optional, 那句帮助)} —— 判据读的是渲染出来的那一列本身。"""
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
    """双向：多出来的与少掉的都点名（判集合，不判顺序）。"""
    problems = []
    missing = sorted(set(wanted) - set(got))
    extra = sorted(set(got) - set(wanted))
    if missing:
        problems.append("%s: in the declaration but not rendered: %s" % (what, missing))
    if extra:
        problems.append("%s: rendered but not in the declaration: %s" % (what, extra))
    return problems


def accepted_backend_names():
    """代码里那一份接受集合（读实现，不在本文件里抄一遍）。"""
    with open(RHI_SOURCE, encoding="utf-8") as handle:
        body = RHI_NAMES.search(handle.read())
    if body is None:
        raise AssertionError("the accepted-set line cannot be read out of src/session/viewport_backends.cpp")
    return re.findall(r'"([^"]+)"', body.group("body"))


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
    """每个入口渲染出的参数名集合 == 声明表里那个入口的集合（双向）。"""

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
        self.assertEqual(sorted(self.tables[PROBE]), ["backend"],
                         "the backend probe must ask only that one question about the backend; every extra entry has to go into ONLY_IN_ONE with a reason")

    def test_dropping_one_rendered_parameter_is_red_and_names_it(self):
        for name in ENTRIES:
            for victim in sorted(self.tables[name]):
                trimmed = [item for item in self.tables[name] if item != victim]
                problems = set_problems(declared_of(name), trimmed,
                                        "the parameter table of entry %r (with %r dropped)" % (name, victim))
                self.assertTrue(problems, "after dropping %r the two-way verdict is still green => it is vacuous" % victim)
                self.assertIn(victim, " ".join(problems))

    def test_inventing_one_rendered_parameter_is_red_and_names_it(self):
        for name in ENTRIES:
            extra = dict(self.tables[name])
            extra["not_declared"] = ("optional", "never declared")
            problems = set_problems(declared_of(name), extra, "the parameter table of entry %r (one parameter too many)" % name)
            self.assertTrue(problems, "after rendering one more parameter the two-way verdict is still green => it is vacuous")
            self.assertIn("not_declared", " ".join(problems))


class TheViewportParamGroupIsOneDeclarationTest(unittest.TestCase):
    """会话来源 + 视口那一组参数在**两个面**上指同一份声明（src/gui/param_groups.cpp）。

    两个面 = 数据路径那条读数（命令行那个程序的算子 viewport_dump）与真窗口渲染那条入口
    （mmdm_gui 的 viewport_render）。判的是名字与那一列的状态：那一组的每一个名字在两个面上都在，
    两个面上多出来的每一个参数都写清了它为什么只在一个面上，同一个名字在两边不许一边 required
    一边 optional（那份共享声明里没有必填这一格）。**那句话**不逐字比：每个面各写自己那句说明是
    这一族的规矩，组内那句逐字相同由 tests/test_89 在入口之间判。
    """

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.dump = rendered_table(operator_page_text(run_cli("--help", DUMP), DUMP))
        cls.render = rendered_table(entry_page_text(run_gui("--help", RENDER), RENDER, declared_of(RENDER)))

    @staticmethod
    def state(row):
        """渲染那一列里的 required / optional（两个面的列宽与列数不同，这一格只有这个词）。"""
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

    def test_the_group_is_not_empty(self):
        shared = sorted(set(self.dump) & set(self.render) & set(GROUP_PARAMS))
        self.assertGreaterEqual(len(shared), 8,
                                "the two faces share only %d parameters, so this verdict reads empty" % len(shared))
        self.assertTrue(self.dump, "the reading %r rendered an empty parameter table: this verdict would be vacuous" % DUMP)

    def test_one_face_dropping_a_group_member_is_red_and_names_it(self):
        broken = dict(self.dump)
        victim = sorted(set(self.dump) & set(self.render) & set(GROUP_PARAMS))[0]
        del broken[victim]
        problems = self.group_problems(broken, self.render)
        self.assertTrue(problems, "after dropping %r from one face this verdict is still green => it is vacuous" % victim)
        self.assertIn(victim, " ".join(problems))

    def test_one_face_flipping_a_state_is_red_and_names_it(self):
        broken = dict(self.render)
        victim = sorted(set(self.dump) & set(self.render) & set(GROUP_PARAMS))[0]
        broken[victim] = (broken[victim][0], "required", broken[victim][1])
        problems = self.group_problems(self.dump, broken)
        self.assertTrue(problems, "after flipping the state of %r this verdict is still green => it is vacuous" % victim)
        self.assertIn(victim, " ".join(problems))

    def test_one_entry_gaining_an_undeclared_group_member_is_red_and_names_it(self):
        broken = dict(self.render)
        broken["newcomer"] = ("optional", "nothing says why this one is here")
        problems = self.group_problems(self.dump, broken)
        self.assertTrue(problems, "after one more parameter without a reason this verdict is still green => it is vacuous")
        self.assertIn("newcomer", " ".join(problems))


class TheBackendNameSetIsTheOneInTheCodeTest(unittest.TestCase):
    """后端名的接受集合按新口径渲染：帮助里那一列 == 代码里那一份；写错的名字点名拒绝。"""

    @classmethod
    def setUpClass(cls):
        cls.help = run_gui("--help", PROBE)
        cls.text = entry_page_text(cls.help, PROBE, declared_of(PROBE))
        cls.accepted = accepted_backend_names()

    def test_the_help_renders_exactly_the_accepted_set(self):
        self.assertEqual(self.help.returncode, 0, fold(self.help.stdout + self.help.stderr))
        rendered = rendered_backend_names(self.text)
        problems = set_problems(self.accepted, rendered, "the \"which backends are accepted\" column of the rhi_probe help")
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_reading_is_not_vacuous(self):
        self.assertGreaterEqual(len(self.accepted), 3,
                                "only %d backend names were read out of the code, the scan fell behind" % len(self.accepted))

    def test_dropping_one_accepted_name_from_the_help_is_red_and_names_it(self):
        rendered = rendered_backend_names(self.text)
        for victim in rendered:
            trimmed = [name for name in rendered if name != victim]
            problems = set_problems(self.accepted, trimmed, "the accepted set (with %r dropped)" % victim)
            self.assertTrue(problems, "after dropping %r from that column the two-way verdict is still green => it is vacuous" % victim)
            self.assertIn(victim, " ".join(problems))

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

    def test_a_misspelling_in_the_help_would_be_visible_to_the_reader(self):
        #   正控：接受的那一列里**没有**写错的名字；反证：把它塞进去，这一列与代码那一列就不相等了。
        rendered = rendered_backend_names(self.text)
        self.assertNotIn("d3d99", rendered)
        problems = set_problems(self.accepted, rendered + ["d3d99"], "the accepted set (one name too many)")
        self.assertTrue(problems)
        self.assertIn("d3d99", " ".join(problems))


class TheBackendProbeRefusesRenderOnlyParametersTest(unittest.TestCase):
    """反证：给后端探针入口喂一个真窗口渲染专用的参数，必须点名拒绝（rc=2）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_the_probe_alone_still_runs(self):
        proc = run_gui(PROBE)
        self.assertNotEqual(proc.returncode, 2, "the backend probe itself must be callable: %s"
                            % fold(proc.stdout + proc.stderr))
        self.assertNotIn("[FAIL]", proc.stdout, fold(proc.stdout + proc.stderr))

    def test_a_render_only_parameter_is_refused_by_name(self):
        #   （参数, 取值, 取值是不是一次运行的产物）—— 只有产物那几样才允许先删再查「拒绝没留下东西」。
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

    def test_a_parameter_the_probe_does_declare_is_not_refused_the_same_way(self):
        #   正控：同一条判定对**它声明的**参数必须给出别的结论，否则「什么都拒绝」也能过。
        proc = run_gui(PROBE, "--backend", "d3d11")
        self.assertNotEqual(proc.returncode, 2,
                            "the backend probe refused even the --backend it declares itself: %s"
                            % fold(proc.stdout + proc.stderr))


class TheReadingsRefusalsAreItsOwnTest(unittest.TestCase):
    """「视口需要模型」这条判决保持，文本按**算子那句拒绝**的形状。

    这一族读的不再是一条入口：那条读数现在是命令行那个程序的内部算子（一次进程、不链 Qt）。判的
    性质没变 —— 同一个名字、同一份声明、同一组具名拒绝（rc=2、点名那个参数、什么都没做、不留产物），
    而"哪条读数拒绝了你"那一格由算子面自己说：命令行那个程序有两处会拒绝（取值那一层按声明的类型
    说话，以及这条读数自己那句），两处都点名这条读数、都以「什么都没做」收尾。真窗口渲染那条入口
    的那条臂仍在这里（它是窗口那个程序自己的声明面）。
    """

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def refusal_of(self, proc):
        """最后一行 stderr 是那条拒绝（前面几行是这一跑自己的日志）。"""
        return (proc.stderr or "").strip().splitlines()[-1] if proc.stderr else ""

    def test_the_reading_refuses_a_missing_model_by_name(self):
        product = tmp("no-model.json")
        rm(product)
        proc = run_cli(DUMP, "--output", product)
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 2, fold(blob))
        self.assertIn("--model", blob, "it must name which parameter is missing: %s" % fold(blob))
        self.assertEqual(proc.stdout, "", "the refusal must have done nothing:\n%s" % proc.stdout)
        self.assertFalse(os.path.exists(product), "the refused run left a product behind: %s" % product)

    def test_the_render_entry_refuses_a_missing_model_by_name_too(self):
        shot = tmp("no-model-shot.png")
        rm(shot)
        proc = run_gui(RENDER, "--shot", shot)
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 2, fold(blob))
        self.assertIn("--model", blob, fold(blob))
        self.assertFalse(os.path.exists(shot), "the refused run left a product behind: %s" % shot)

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

    def test_a_value_the_reading_can_use_is_not_refused_that_way(self):
        #   正控：同一条判定对**合法**的那一次必须给出别的结论，否则「什么都拒绝」也能过。
        product = tmp("good-value.json")
        rm(product)
        proc = run_cli(DUMP, "--output", product, "--model", MODEL, "--frame", "3", "--start", "0",
                       "--print-vertices", "1", "--viewport-size", "640x480")
        self.assertEqual(proc.returncode, 0, fold(proc.stdout + proc.stderr))
        self.assertTrue(os.path.isfile(product), "a legal value produced no product")

    def test_the_upper_bound_is_the_one_the_picture_path_has(self):
        #   这一条判的是那两个尺寸**真的**各得到什么结论，不是帮助里那句话：上界那一份声明住
        #   session/screenshot_limits.h，界面层那条截图路与这条读数读的是同一个符号。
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
        #   正控：同一个判定对**给足了**的那一次必须给出别的结论。
        product = tmp("with-model.json")
        rm(product)
        proc = run_cli(DUMP, "--output", product, "--model", MODEL)
        self.assertEqual(proc.returncode, 0, fold(proc.stdout + proc.stderr))
        self.assertTrue(os.path.isfile(product), "a model was given but no product was written: %s" % fold(proc.stdout))


if __name__ == "__main__":
    unittest.main(verbosity=2)
