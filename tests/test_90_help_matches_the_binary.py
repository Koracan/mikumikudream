#!/usr/bin/env python3
"""帮助里起行的每个长名，二进制**真的**收；注册表声明的每个参数，帮助**真的**印。

这条判据是票 09 换掉文本代理之后的那一条。原来 test_67 那条判据问的是
"解析器认得的名字"（= 在 main.cpp + 四个 *_cli.cpp 里**扫引号里的长 flag**），
而"帮助里起行的名字"也是从源码读出来的 —— **三份过时的名单可以互相作证**：
实测过「--help 里有 --gizmo-dump，而二进制当场拒收它」，判据却是绿的。

所以这里**不扫源码**：每一个候选名字都要**跑一次二进制**，用一个稳定的读数判"它被收下了"：

* 探针给的是一条**只缺一个值**的命令行（`--X --X` / `mmdm_gui <入口> --X --X`）。
  那个名字声明了而且吃值 ⇒ 解析期点名"要一个值"；没声明 ⇒ 解析期点名"没有这个参数"。
  两者都是解析期拒绝，所以**任何入口都不会被真跑起来**（timeline_window / gizmo_window /
  viewport_render 那几条会开一个真窗口）。
* 拿一个**控制组**名字（谁都没声明过的那个）跑同一条命令行；
* 把两边的输出里那个名字换成同一个占位符之后**逐字比**：不同 = 它被收下了。

判的是**行为**（二进制对这个名字与对控制组那个名字说得不一样吗），不判任何一句措辞、不判
某一个码。帮助里印着、而二进制照着"没有这个 flag"拒掉的那个名字，两边会逐字相同 ⇒ 读出 False。

两个方向都判：帮助里起行的名字必须被收下（抓"帮助对用户说了谎"），注册表声明的参数必须
在**它那条入口**的帮助里起行（抓"声明漂了、帮助没跟上"）。多出来的每一条都点名。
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
from test_87_gui_entries import read_declaration, listed_entries  # noqa: E402

#   帮助里"起行的长名" = 一行的行首是它（前面只有空白）。段与段粘在一起时它就不再起行，
#   于是这条读数顺带也是"每段自己起一行"的那一半形状。
ENTRY_LINE = re.compile(r"^[ \t]+(?P<name>--[a-z][a-z0-9-]*)\b")

#   控制组：谁都没声明过的名字（两处各一个，一个给全局 flag 位，一个给入口的参数位）。
CONTROL_GLOBAL = "--zz-no-such-flag-control-9f2a"
CONTROL_GLOBAL_NAME = CONTROL_GLOBAL.lstrip("-")
CONTROL_PARAM = "zz-no-such-parameter-control-9f2a"

PLACEHOLDER = "<the name under test>"

VERDICT_CACHE = {}
STAGE_CACHE = {}


def flatten(text):
    """一行的摘要：判词塞多行输出会被最后一句警告盖住，判据判了什么就看不见了。"""
    return " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())


def normalise(text, name):
    """把被测名字换成占位符，于是"程序对一个名字说的话"与"对另一个名字说的话"可以直接比。"""
    return (text or "").replace("--" + name, PLACEHOLDER).replace(name, PLACEHOLDER)


def argv_for(name, entry=None):
    if entry is None:
        return ["--" + name] * 3
    return [entry, "--" + name, "--" + name]


def verdict(argv):
    proc = run_gui(*argv)
    return proc.returncode, flatten(proc.stdout), flatten(proc.stderr)


def accepted(name, entry=None):
    """二进制**真的**收这个长名吗？判据是它与控制组那个名字的判决**逐字不同**。

    探针给的是一条"只缺一个值"的命令行（--X --X / mmdm_gui <入口> --X --X）：那个名字声明了而且
    吃值 ⇒ 解析期点名"要一个值"；没声明 ⇒ 解析期点名"没有这个参数"。两者不同 = 它被收下了。
    """
    key = (entry, name)
    if key in VERDICT_CACHE:
        return VERDICT_CACHE[key]
    probe = verdict(argv_for(name, entry))
    if entry is None:
        control, control_name = verdict([CONTROL_GLOBAL] * 3), CONTROL_GLOBAL_NAME
    else:
        control, control_name = verdict([entry, "--" + CONTROL_PARAM, "--" + CONTROL_PARAM]), CONTROL_PARAM
    probe = (probe[0], probe[1], normalise(probe[2], name))
    control = (control[0], control[1], normalise(control[2], control_name))
    VERDICT_CACHE[key] = probe != control
    return VERDICT_CACHE[key]


def verdict_note(name, entry=None):
    """判据红的时候用它点名：两个读数各是什么（证据是命令，不是源码）。"""
    probe = run_gui(*argv_for(name, entry))
    if entry is None:
        control = run_gui(*[CONTROL_GLOBAL] * 3)
    else:
        control = run_gui(entry, "--" + CONTROL_PARAM, "--" + CONTROL_PARAM)
    return ("%s -> rc=%d %r ; control %s -> rc=%d %r"
            % (" ".join(argv_for(name, entry)), probe.returncode, flatten(probe.stderr)[:220],
               " ".join(argv_for(CONTROL_GLOBAL_NAME if entry is None else CONTROL_PARAM, entry)),
               control.returncode, flatten(control.stderr)[:220]))


def starts_with(line, name):
    match = ENTRY_LINE.match(line)
    return match is not None and match.group("name") == name


def line_head_names(text):
    """这份帮助里起行的长名（{名字: 它起行的那些行号}）。"""
    found = {}
    for number, line in enumerate((text or "").split("\n"), 1):
        match = ENTRY_LINE.match(line)
        if match:
            found.setdefault(match.group("name"), []).append(number)
    return found


def stage_one():
    if "list" not in STAGE_CACHE:
        proc = run_gui("--help")
        if proc.returncode != 0:
            raise AssertionError("mmdm_gui --help is not green (rc=%d): %s"
                                 % (proc.returncode, flatten(proc.stdout + proc.stderr)))
        STAGE_CACHE["list"] = proc.stdout
    return STAGE_CACHE["list"]


def stage_two(entry):
    if entry not in STAGE_CACHE:
        proc = run_gui("--help", entry)
        if proc.returncode != 0:
            raise AssertionError("mmdm_gui --help %s is not green (rc=%d): %s"
                                 % (entry, proc.returncode, flatten(proc.stdout + proc.stderr)))
        STAGE_CACHE[entry] = proc.stdout
    return STAGE_CACHE[entry]


def both_stages(declared):
    return stage_one(), {name: stage_two(name) for name, _visibility, _params in declared}


def two_way(wanted, got, what):
    """双向：多出来的与少掉的都点名（判集合，不判顺序也不判措辞）。"""
    missing = sorted(set(wanted) - set(got))
    extra = sorted(set(got) - set(wanted))
    problems = []
    if missing:
        problems.append("%s: the declaration asks for it but the help does not have it: %s" % (what, missing))
    if extra:
        problems.append("%s: the help has it but no call site declares it: %s" % (what, extra))
    return problems


#: 假入口只活在**判据里**：它没有实现、不在注册表、不会进任何产品代码。它存在的唯一理由是让
#: 同一个双向判定对"声明里多出来一个入口"发红 —— 于是"加一条声明，两段帮助就自动带上它"
#: 是被钉着的，而不是被相信的。
FAKE_ENTRY = ("fake_probe", "Visible", ["made_up_param"])


class TheHelpNamesAreTheOnesTheBinaryTakesTest(unittest.TestCase):
    """方向一：帮助里起行的每个长名，真跑一次二进制，它必须被收下。"""

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()
        cls.stage1, cls.stages = both_stages(cls.declared)

    def smuggled_problems(self, stage1=None, stages=None):
        stage1 = self.stage1 if stage1 is None else stage1
        stages = self.stages if stages is None else stages
        problems = []
        for name, numbers in sorted(line_head_names(stage1).items()):
            if not accepted(name.lstrip("-")):
                problems.append("line %s of the first-stage help starts %s: the binary does not take it -- %s"
                                % (numbers[0], name, verdict_note(name.lstrip("-"))))
        for entry, text in sorted(stages.items()):
            for name, numbers in sorted(line_head_names(text).items()):
                if not accepted(name.lstrip("-"), entry):
                    problems.append("the help of entry %s, line %s starts %s: that entry does not take it -- %s"
                                    % (entry, numbers[0], name, verdict_note(name.lstrip("-"), entry)))
        return problems

    def test_the_two_stages_are_not_empty(self):
        self.assertTrue(self.stage1.strip())
        self.assertGreaterEqual(len(self.stages), 8, "only %d entries rendered a second stage" % len(self.stages))

    def test_every_name_the_help_starts_a_line_is_one_the_binary_takes(self):
        problems = self.smuggled_problems()
        self.assertEqual(problems, [],
                         "%d names are printed in the help and the binary does not take them:\n%s" % (len(problems), "\n".join(problems)))

    def test_the_control_name_itself_reads_as_not_accepted(self):
        #   反证的前提：上面那个读数**有分辨力**。控制组那个名字（谁都没声明过）必须读成
        #   "不收"，否则上面那一条对任何东西都是绿的。
        self.assertFalse(accepted(CONTROL_GLOBAL_NAME),
                         "the control %s reads as \"accepted\" => this criterion has no teeth" % CONTROL_GLOBAL)
        entry = self.declared[0][0]
        self.assertFalse(accepted(CONTROL_PARAM, entry),
                         "the control %s is taken by the entry %s => this criterion has no teeth" % (CONTROL_PARAM, entry))

    def test_a_name_put_back_into_the_help_is_red_and_names_it(self):
        #   反证（把票 07 那笔实测原样复现）：把一个**没有任何解析器会比**的名字塞回第一段
        #   帮助 —— 那棵树上就是这样：--gizmo-dump 印在帮助里、二进制当场拒收，而旧判据是绿的。
        smuggled = "  --gizmo-dump <file.json>   a data path nobody parses anymore"
        marker = "\n(--help reads"
        self.assertIn(marker, self.stage1, "this counter-evidence has no material on this machine (did the shape of the help change?)")
        broken = self.stage1.replace(marker, "\n" + smuggled + marker, 1)
        self.assertIn("--gizmo-dump", broken)
        problems = self.smuggled_problems(stage1=broken)
        self.assertTrue(problems, "after putting --gizmo-dump back into the help this verdict is still green => it is vacuous")
        self.assertIn("--gizmo-dump", " ".join(problems))

    def test_the_reading_is_not_vacuous(self):
        #   这一臂量的是"判据还扫得到东西"：两段帮助里起行的长名要有一批，而且每个都被
        #   真跑过一遍（VERDICT_CACHE 里那份读数就是证据）。
        heads = set(line_head_names(self.stage1))
        for text in self.stages.values():
            heads.update(line_head_names(text))
        self.assertGreaterEqual(len(heads), 20,
                                "only %d long names start a line across the two help stages => this criterion cannot see anything" % len(heads))
        self.assertGreaterEqual(len(VERDICT_CACHE), len(heads),
                                "only %d names were really run but there are %d candidates" % (len(VERDICT_CACHE), len(heads)))


class TheDeclaredParametersAllStartALineTest(unittest.TestCase):
    """方向二：注册表声明的每个参数，在**它那条入口**的帮助里必须起行，并且被那条入口收下。"""

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()
        cls.stage1, cls.stages = both_stages(cls.declared)

    def test_every_declared_parameter_starts_a_line_and_is_taken(self):
        problems = []
        for entry, _visibility, params in self.declared:
            heads = line_head_names(self.stages[entry])
            for param in params:
                name = "--" + param
                if name not in heads:
                    problems.append("%s declares %s, it does not start a line in \"mmdm_gui --help %s\""
                                    % (entry, name, entry))
                elif not accepted(param, entry):
                    problems.append("%s declares %s, but that entry of the binary does not take it -- %s"
                                    % (entry, name, verdict_note(param, entry)))
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_declared_visible_set_is_exactly_the_first_stage_list(self):
        #   票面的第一条清单也顺带在这里判：声明里的可见集合 == 第一段清单（双向）。
        #   每一段帮助都由那张声明渲染，所以这条判的是"帮助没有手抄第二份名单"。
        visible = {name for name, visibility, _params in self.declared if visibility == "Visible"}
        problems = two_way(visible, set(listed_entries(self.stage1)),
                           "the first-stage list (every visible entry has to be in it, every internal entry must not be in it)")
        self.assertEqual(problems, [], "%s" % problems)

    def test_dropping_one_parameter_from_a_rendered_table_is_red_and_names_it(self):
        #   反证：把渲染出来的那一行摘掉之后，同一个判定必须点名它（它判的就是"起行"这件事）。
        checked = 0
        for entry, _visibility, params in self.declared:
            if not params:
                continue
            victim = params[0]
            trimmed = "\n".join(line for line in self.stages[entry].split("\n")
                                 if not starts_with(line, "--" + victim))
            problems = two_way(params, [name.lstrip("-") for name in line_head_names(trimmed)],
                               "the parameter table of entry %s (after dropping %s)" % (entry, victim))
            checked += 1
            self.assertTrue(problems, "entry %s: the two-way verdict is still green after dropping %s => it is vacuous"
                            % (entry, victim))
            self.assertIn(victim, " ".join(problems))
        self.assertGreaterEqual(checked, 8, "only %d entries were walked, the traversal did not cover them all" % checked)


class AFakeEntryShowsUpInBothStagesTest(unittest.TestCase):
    """假入口（只在判据里）：同一个双向判定对"声明里多出来一个入口"发红。

    票面的第三条：**加一条声明，两段帮助就自动带上它，而不用改任何渲染代码**。判据判不了
    "渲染代码有没有被改"（那是评审的事），它判的是这条**关系**：声明 ⊆ 两段帮助，双向。
    假入口就是这条关系的反面 —— 它一旦进声明，第一段清单与第二段参数表都必须立刻有它。
    """

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()
        cls.stage1, cls.stages = both_stages(cls.declared)
        cls.fake_name, cls.fake_visibility, cls.fake_params = FAKE_ENTRY

    def visible_set(self, declared):
        return {name for name, visibility, _params in declared if visibility == "Visible"}

    def test_the_fake_entry_is_nowhere_in_the_product(self):
        #   正控：判据跑的时候它确实不在声明、不在清单、也不可被调用（否则这一族是空转的）。
        self.assertNotIn(self.fake_name, self.visible_set(self.declared))
        self.assertNotIn(self.fake_name, listed_entries(self.stage1))
        refused = run_gui(self.fake_name)
        self.assertEqual(refused.returncode, 2,
                         "the fake entry %r can be called today (rc=%d)" % (self.fake_name, refused.returncode))

    def test_adding_it_to_the_declaration_makes_the_same_check_red_and_names_it(self):
        declared = list(self.declared) + [FAKE_ENTRY]
        visible = self.visible_set(declared)
        listed = set(listed_entries(self.stage1))
        problems = two_way(visible, listed, "the first-stage list (after adding the fake entry %s)" % self.fake_name)
        self.assertTrue(problems, "after adding the fake entry into the declaration the two-way verdict is still green => it is vacuous")
        joined = " ".join(problems)
        self.assertIn(self.fake_name, joined, "when it goes red it has to name which entry it is: %s" % joined)
        #   第二段同理：它连自己的帮助都渲染不出来（那个名字不是入口），所以第一段与第二段
        #   一起被这条关系钉着 —— 不需要任何渲染代码的改动，两段就都欠它。
        self.assertEqual(run_gui("--help", self.fake_name).returncode, 2,
                         "the second stage of the fake entry %r rendered after all" % self.fake_name)
        self.assertNotIn(self.fake_name, self.stages,
                         "the fake entry %r suddenly has its own second stage" % self.fake_name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
