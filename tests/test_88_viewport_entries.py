#!/usr/bin/env python3
"""视口的三个入口（数据路径 / 真窗口渲染 / 后端探针）与后端名。

判的是**行为与集合**，不判措辞：

* 三个入口各自渲染出的参数名集合 == 声明表（src/gui/entries.cpp）里那个入口的集合，双向。
* 会话来源 + 视口那一组参数在数据路径与真窗口渲染两个入口里是**同一份声明**：参数名与那句
  帮助（含义与默认值就在那句话里）逐字相同；只在一个入口里有的参数，逐条写清为什么。
* 后端名的接受集合 == 代码里那一份名单（读 src/gui/viewport_rhi.cpp，不在这里抄第二遍）；
  写错的名字点名 + rc=2，且**不许**静默退化成默认后端。
* 「视口需要模型」这条判决保持，文本按新口径（入口那句拒绝 + 什么都没做）。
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
from test_87_gui_entries import (  # noqa: E402
    PARAM_ROW,
    PARAMS_HEADING,
    block_after,
    fold,
    read_declaration,
)

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "chain-hang.pmx")
TMP = os.path.join(ROOT, "build", "test-tmp", "t88-viewport-entries")
DECLARATION = os.path.join(ROOT, "src", "gui", "entries.cpp")
RHI_SOURCE = os.path.join(ROOT, "src", "gui", "viewport_rhi.cpp")

DUMP = "viewport_dump"
RENDER = "viewport_render"
PROBE = "rhi_probe"
ENTRIES = (DUMP, RENDER, PROBE)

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
REFUSAL = re.compile(r"^\[FAIL\] entry '(?P<entry>[a-z_]+)' (?P<rest>.*); nothing was done$")


def declared_of(name):
    for entry, _visibility, params in read_declaration():
        if entry == name:
            return params
    raise AssertionError("声明表里没有入口 %r" % name)


def rendered_table(entry_help):
    """{参数名: (required/optional, 那句帮助)} —— 判据读的是渲染出来的那一列本身。"""
    out = {}
    for line in block_after(entry_help, PARAMS_HEADING):
        match = PARAM_ROW.match(line)
        if match is None:
            raise AssertionError("参数表里有一行不是「参数名 …」：%r" % line)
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
        problems.append("%s：声明里有而渲染没有的：%s" % (what, missing))
    if extra:
        problems.append("%s：渲染里有而声明没有的：%s" % (what, extra))
    return problems


def accepted_backend_names():
    """代码里那一份接受集合（读实现，不在本文件里抄一遍）。"""
    with open(RHI_SOURCE, encoding="utf-8") as handle:
        body = RHI_NAMES.search(handle.read())
    if body is None:
        raise AssertionError("src/gui/viewport_rhi.cpp 里读不到接受集合那一行")
    return re.findall(r'"([^"]+)"', body.group("body"))


def rendered_backend_names(help_text):
    match = BACKEND_LIST.search(help_text)
    if match is None:
        raise AssertionError("rhi_probe 的帮助里没有渲染「接受哪几个后端」：%s" % help_text[:2000])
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
                raise AssertionError("--help %s 必须渲染得出来：%s" % (name, fold(proc.stdout + proc.stderr)))
            cls.tables[name] = rendered_table(proc.stdout)

    def test_every_entry_renders_exactly_what_it_declares(self):
        for name in ENTRIES:
            with self.subTest(entry=name):
                problems = set_problems(declared_of(name), self.tables[name], "入口 %r 的参数表" % name)
                self.assertEqual(problems, [], "%s" % problems)

    def test_the_reading_is_not_vacuous(self):
        for name in ENTRIES:
            with self.subTest(entry=name):
                self.assertTrue(self.tables[name],
                                "入口 %r 渲染出一个空的参数表，这条判定会空转" % name)
        self.assertEqual(sorted(self.tables[PROBE]), ["backend"],
                         "the backend probe must ask only that one question about the backend; every extra entry has to go into ONLY_IN_ONE with a reason")

    def test_dropping_one_rendered_parameter_is_red_and_names_it(self):
        for name in ENTRIES:
            for victim in sorted(self.tables[name]):
                trimmed = [item for item in self.tables[name] if item != victim]
                problems = set_problems(declared_of(name), trimmed,
                                        "入口 %r 的参数表（摘掉 %r 之后）" % (name, victim))
                self.assertTrue(problems, "摘掉 %r 之后双向判定还是绿的 ⇒ 它是空转的" % victim)
                self.assertIn(victim, " ".join(problems))

    def test_inventing_one_rendered_parameter_is_red_and_names_it(self):
        for name in ENTRIES:
            extra = dict(self.tables[name])
            extra["not_declared"] = ("optional", "never declared")
            problems = set_problems(declared_of(name), extra, "入口 %r 的参数表（多渲染了一个）" % name)
            self.assertTrue(problems, "after rendering one more parameter the two-way verdict is still green => it is vacuous")
            self.assertIn("not_declared", " ".join(problems))


class TheViewportParamGroupIsOneDeclarationTest(unittest.TestCase):
    """会话来源 + 视口那一组参数在数据路径与真窗口渲染两个入口里逐字相同。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.dump = rendered_table(run_gui("--help", DUMP).stdout)
        cls.render = rendered_table(run_gui("--help", RENDER).stdout)

    def group_problems(self, dump, render):
        problems = []
        for name in GROUP_PARAMS:
            if name not in dump:
                problems.append("参数组里的 %s 不在 %r 的声明里" % (name, DUMP))
            if name not in render:
                problems.append("参数组里的 %s 不在 %r 的声明里" % (name, RENDER))
            elif name in dump and dump[name] != render[name]:
                problems.append("参数组里 %s 在两个入口里不是同一句（一个名字一个含义一个默认值）：%r vs %r"
                                % (name, dump[name], render[name]))
        for owner, table in ((DUMP, dump), (RENDER, render)):
            for name in sorted(set(table) - set(GROUP_PARAMS)):
                if (owner, name) not in ONLY_IN_ONE:
                    problems.append("参数 %s 不属于参数组却没有写理由（要么写进 GROUP_PARAMS 并给理由，"
                                    "要么写进 ONLY_IN_ONE）" % name)
        return problems

    def test_the_group_reads_identically_in_both_entries(self):
        problems = self.group_problems(self.dump, self.render)
        self.assertEqual(problems, [], "参数组不是一份声明：%s" % problems)

    def test_the_group_is_not_empty(self):
        shared = sorted(set(self.dump) & set(self.render) & set(GROUP_PARAMS))
        self.assertGreaterEqual(len(shared), 8,
                                "两个入口只共享了 %d 个参数，这条判定读空了" % len(shared))

    def test_one_entry_changing_a_default_is_red_and_names_it(self):
        broken = dict(self.render)
        victim = sorted(set(self.dump) & set(self.render) & set(GROUP_PARAMS))[0]
        broken[victim] = (broken[victim][0], "a different meaning and a different default")
        problems = self.group_problems(self.dump, broken)
        self.assertTrue(problems, "把 %r 的那句帮助改掉之后这条判定还是绿的 ⇒ 它是空转的" % victim)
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
        cls.accepted = accepted_backend_names()

    def test_the_help_renders_exactly_the_accepted_set(self):
        self.assertEqual(self.help.returncode, 0, fold(self.help.stdout + self.help.stderr))
        rendered = rendered_backend_names(self.help.stdout)
        problems = set_problems(self.accepted, rendered, "rhi_probe 帮助里「接受哪几个后端」那一列")
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_reading_is_not_vacuous(self):
        self.assertGreaterEqual(len(self.accepted), 3,
                                "从代码里只读到 %d 个后端名，扫描没跟上" % len(self.accepted))

    def test_dropping_one_accepted_name_from_the_help_is_red_and_names_it(self):
        rendered = rendered_backend_names(self.help.stdout)
        for victim in rendered:
            trimmed = [name for name in rendered if name != victim]
            problems = set_problems(self.accepted, trimmed, "接受集合（摘掉 %r 之后）" % victim)
            self.assertTrue(problems, "把 %r 从那一列里摘掉之后双向判定还是绿的 ⇒ 它是空转的" % victim)
            self.assertIn(victim, " ".join(problems))

    def test_every_accepted_name_is_accepted_and_a_misspelling_is_refused(self):
        os.makedirs(TMP, exist_ok=True)
        for name in self.accepted:
            with self.subTest(backend=name):
                proc = run_gui(PROBE, "--backend", name)
                self.assertNotEqual(proc.returncode, 2,
                                    "接受集合里的 %r 被当成用法错拒绝了：%s"
                                    % (name, fold(proc.stdout + proc.stderr)))
        refused = run_gui(PROBE, "--backend", "d3d99")
        blob = fold(refused.stdout + refused.stderr)
        self.assertEqual(refused.returncode, 2, blob)
        self.assertIn("d3d99", blob, "拒绝要点名那个写错的名字：%s" % blob)
        for name in self.accepted:
            self.assertIn(name, blob, "拒绝必须把接受的那一列列出来（写错的名字不许被猜成默认的）：%s" % blob)
        self.assertEqual(refused.stdout, "",
                         "拒绝就是什么都没做：stdout 不许有半屏东西\n%s" % refused.stdout)

    def test_a_misspelling_in_the_help_would_be_visible_to_the_reader(self):
        #   正控：接受的那一列里**没有**写错的名字；反证：把它塞进去，这一列与代码那一列就不相等了。
        rendered = rendered_backend_names(self.help.stdout)
        self.assertNotIn("d3d99", rendered)
        problems = set_problems(self.accepted, rendered + ["d3d99"], "接受集合（多渲染了一个）")
        self.assertTrue(problems)
        self.assertIn("d3d99", " ".join(problems))


class TheBackendProbeRefusesRenderOnlyParametersTest(unittest.TestCase):
    """反证：给后端探针入口喂一个真窗口渲染专用的参数，必须点名拒绝（rc=2）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_the_probe_alone_still_runs(self):
        proc = run_gui(PROBE)
        self.assertNotEqual(proc.returncode, 2, "后端探针本身必须是可被调用的：%s"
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
                                 "后端探针收下了它没声明的 %r：%s" % (parameter, blob))
                self.assertIn(parameter, blob, "拒绝要点名那个参数：%s" % blob)
                self.assertEqual(proc.stdout, "",
                                 "拒绝就是什么都没做：stdout 不许有半屏东西\n%s" % proc.stdout)
                if product:
                    self.assertFalse(os.path.exists(value),
                                     "被拒绝的那一次留下了产物：%s" % value)

    def test_the_refusal_says_which_entry_refused_and_that_nothing_was_done(self):
        proc = run_gui(PROBE, "--shot", tmp("probe-shot-2.png"))
        blob = (proc.stderr or "").strip().splitlines()[-1] if proc.stderr else ""
        match = REFUSAL.match(blob)
        self.assertIsNotNone(match, "拒绝文本不是入口那句（点名入口、说明为什么、什么都没做）：%r" % blob)
        self.assertEqual(match.group("entry"), PROBE, blob)
        self.assertIn("--shot", blob, blob)

    def test_a_parameter_the_probe_does_declare_is_not_refused_the_same_way(self):
        #   正控：同一条判定对**它声明的**参数必须给出别的结论，否则「什么都拒绝」也能过。
        proc = run_gui(PROBE, "--backend", "d3d11")
        self.assertNotEqual(proc.returncode, 2,
                            "后端探针连自己声明的 --backend 都拒绝了：%s"
                            % fold(proc.stdout + proc.stderr))


class TheViewportNeedsAModelTest(unittest.TestCase):
    """「视口需要模型」这条判决保持，文本按新口径。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_the_data_path_refuses_a_missing_model_by_name(self):
        product = tmp("no-model.json")
        rm(product)
        proc = run_gui(DUMP, "--output", product)
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 2, fold(blob))
        self.assertIn("--model", blob, "必须点名缺的是哪一个参数：%s" % fold(blob))
        self.assertEqual(proc.stdout, "", "拒绝就是什么都没做：\n%s" % proc.stdout)
        self.assertFalse(os.path.exists(product), "被拒绝的那一次留下了产物：%s" % product)

    def test_the_render_entry_refuses_a_missing_model_by_name_too(self):
        shot = tmp("no-model-shot.png")
        rm(shot)
        proc = run_gui(RENDER, "--shot", shot)
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 2, fold(blob))
        self.assertIn("--model", blob, fold(blob))
        self.assertFalse(os.path.exists(shot), "被拒绝的那一次留下了产物：%s" % shot)

    def test_the_text_is_the_entry_shaped_one(self):
        proc = run_gui(DUMP, "--output", tmp("no-model-2.json"))
        blob = (proc.stderr or "").strip().splitlines()[-1] if proc.stderr else ""
        match = REFUSAL.match(blob)
        self.assertIsNotNone(match, "文本不是入口那句：%r" % blob)
        self.assertEqual(match.group("entry"), DUMP, blob)
        self.assertIn("--model", blob, blob)

    def test_a_value_the_entry_cannot_use_is_refused_in_the_same_shape(self):
        cases = ((["--frame", "x"], "not-a-number"),
                 (["--start", "-1"], "negative-start"),
                 (["--start", "4", "--frame", "3"], "frame-before-start"),
                 (["--print-vertices", "-1"], "negative-print"),
                 (["--viewport-size", "0x800"], "zero-side"))
        for argv, tag in cases:
            with self.subTest(case=tag):
                product = tmp("bad-value-%s.json" % tag)
                rm(product)
                proc = run_gui(*([DUMP] + argv + ["--output", product, "--model", MODEL]))
                blob = (proc.stderr or "").strip().splitlines()[-1] if proc.stderr else ""
                match = REFUSAL.match(blob)
                self.assertIsNotNone(match, "取值不合法也要用入口那一句点名拒绝：%r" % blob)
                self.assertEqual(proc.returncode, 2, blob)
                self.assertFalse(os.path.exists(product), "被拒绝的那一次留下了产物：%s" % product)

    def test_a_value_the_entry_can_use_is_not_refused_that_way(self):
        #   正控：同一条判定对**合法**的那一次必须给出别的结论，否则「什么都拒绝」也能过。
        product = tmp("good-value.json")
        rm(product)
        proc = run_gui(DUMP, "--output", product, "--model", MODEL, "--frame", "3", "--start", "0",
                       "--print-vertices", "1", "--viewport-size", "640x480")
        self.assertEqual(proc.returncode, 0, fold(proc.stdout + proc.stderr))
        self.assertTrue(os.path.isfile(product), "a legal value produced no product")

    def test_giving_a_model_runs(self):
        #   正控：同一个判定对**给足了**的那一次必须给出别的结论。
        product = tmp("with-model.json")
        rm(product)
        proc = run_gui(DUMP, "--output", product, "--model", MODEL)
        self.assertEqual(proc.returncode, 0, fold(proc.stdout + proc.stderr))
        self.assertTrue(os.path.isfile(product), "给了模型却没有落产物：%s" % fold(proc.stdout))


if __name__ == "__main__":
    unittest.main(verbosity=2)
