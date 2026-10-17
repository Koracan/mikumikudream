#!/usr/bin/env python3
"""帮助说的与二进制收的是同一份声明：两段帮助的集合差 + 每个入口一条「全声明 + 控制名」探针。

票 09 把这条判据从「扫源码里的引号」换成了「真跑一次二进制」；票 02 换的是它的**粒度** ——
这是换判据，不是等价重构。今天这三条性质各自靠什么证明：

* **帮助不说谎**（帮助里起行的每个长名，二进制都真的收）：判**集合差** —— 每一段入口帮助里起行
  的长名 vs 声明表给那个入口的那一份（双向）。声明表是帮助渲染与 argv 解析共同读的那一张
  （src/gui/entries.cpp），所以「渲染手抄了第二份名单」当场在这个差里露出来。
* **声明真的被收下**（声明表里的每个名字，那条入口都真的收）：每个入口**一条**探针 —— 命令行先给全
  它声明的每个名字（--名字=1 的形状，解析期只看名字不看值），最后给一个谁都没声明过的**控制名**。
  解析从左往右走、遇到第一个不认识的名字就停 ⇒ 走到控制名就等于说「前面那些名字一个不落地都收下
  了」；它一旦停在某个已声明的名字上，那一条就点名那个名字。
* **第一段帮助里的全局 flag**（--help / --version / --port / --no-port / --api-json）：它们是一小撮
  固定的名字，不随入口表长大，所以仍然一条一个探针 —— 判的仍然是「帮助印了它，二进制就真的收它」
  （与一个控制组名字的判决逐字不同）。

原来这里是「帮助里每个长名字都真跑一次那个二进制」（每个名字一条探针 + 一条控制组）：那是每入口 ×
每名字的矩阵，随产品规模二次方长。今天没有一处覆盖变薄 —— 第一条判「帮助 ⊆ 声明」（多印的名字
点名），第二条判「声明 ⊆ 被收下」（探针走到控制名，外加它自报的那份声明与表两向对齐），两条合起来
正是原先「帮助里印的每个名字都被收下」。每条性质各自带一条会红的反证，反证喂的是**同一个**判定函数
（table_problems / taken_problems），并且必须点名。

**「it declares: …」那一句是仪器对账，不是措辞判据**：判据从源码正则里读一份声明（read_declaration），
二进制在它自己那条拒绝里也报一份（--a, --b, …）—— 两条读数按**集合**比（顺序不进任何断言），于是
「声明表里有一个名字解析器并不认」当场点名。没有这一条，源码那句正则就是唯一的读数，而它恰恰是判据
自己手抄的那一半。读不到时这一臂**响亮地红**（"这一趟读不到二进制自报的声明集合"），不是把
"读不到"当成"措辞变了"来判。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_59_window_wiring import run_raw as run_gui  # noqa: E402
from test_87_gui_entries import listed_entries, read_declaration  # noqa: E402

#   帮助里"起行的长名" = 一行的行首是它（前面只有空白）。段与段粘在一起时它就不再起行，
#   于是这条读数顺带也是"每段自己起一行"的那一半形状。
ENTRY_LINE = re.compile(r"^[ \t]+(?P<name>--[a-z][a-z0-9-]*)\b")

#   控制组：谁都没声明过的名字（第一段帮助那一位给全局 flag，入口的参数位用下面那一个）。
CONTROL_GLOBAL = "--zz-no-such-flag-control-9f2a"
CONTROL_GLOBAL_NAME = CONTROL_GLOBAL.lstrip("-")
CONTROL_PARAM = "zz-no-such-parameter-control-9f2a"

PLACEHOLDER = "<the name under test>"

#   解析期拒绝的那一个码（它说"什么都没做"）：本模块只在读数里用它，判据不判"非零"。
REFUSAL_EXIT = 2

#   一次拒绝里那两处**结构**：它停在哪个名字上，以及它自报的那一份声明。两句都不是判据判的措辞，
#   判的是它们**点名的集合**；读不到时下面会把它当成"这条臂失去了材料"（红，不是绿）。
NO_PARAMETER = re.compile(r"has no parameter (?P<name>--[a-z][a-z0-9-]*)")
DECLARES_CLAUSE = re.compile(r"it declares: (?P<names>[^;]*)")
DECLARES_NOTHING = "it declares no parameters"

#   全局 flag 那份读数：名字 -> 二进制收不收（一条探针 + 一条控制组，判一次就够）。
GLOBAL_CACHE = {}
#   两段帮助的渲染：键是"哪一段"（None = 第一段清单，入口名 = 那个入口的参数表）。两件事两格。
STAGE_CACHE = {}
#   每个入口那一条「全声明 + 控制名」探针的读数：键是入口名（它同时也是"这一臂真的跑过"的证据）。
PROBE_CACHE = {}


def flatten(text):
    """一行的摘要：判词塞多行输出会被最后一句警告盖住，判据判了什么就看不见了。"""
    return " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())


def normalise(text, name):
    """把被测名字换成占位符，于是"程序对一个名字说的话"与"对另一个名字说的话"可以直接比。"""
    return (text or "").replace("--" + name, PLACEHOLDER).replace(name, PLACEHOLDER)


def global_flag_taken(name):
    """第一段帮助里那个全局 flag，二进制**真的**收吗？判据是它与控制组那个名字的判决**逐字不同**。

    探针给的是一条"只缺一个值"的命令行（--X --X --X）：那个名字收下了 ⇒ 解析期点名它自己那件事
    （要一个值 / 少一个数字 / 只能给一次）；没声明 ⇒ 点名"没有这个 flag"。两者不同 = 它被收下了。
    """
    if name in GLOBAL_CACHE:
        return GLOBAL_CACHE[name]
    probe = run_gui(*(["--" + name] * 3))
    control = run_gui(*([CONTROL_GLOBAL] * 3))
    left = (probe.returncode, flatten(probe.stdout), normalise(probe.stderr, name))
    right = (control.returncode, flatten(control.stdout), normalise(control.stderr, CONTROL_GLOBAL_NAME))
    GLOBAL_CACHE[name] = left != right
    return GLOBAL_CACHE[name]


def global_flag_note(name):
    """判据红的时候用它点名：两个读数各是什么（证据是命令，不是源码）。"""
    probe = run_gui(*(["--" + name] * 3))
    control = run_gui(*([CONTROL_GLOBAL] * 3))
    return ("--%s -> rc=%d %r ; control %s -> rc=%d %r"
            % (name, probe.returncode, flatten(probe.stderr)[:220],
               CONTROL_GLOBAL, control.returncode, flatten(control.stderr)[:220]))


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


def line_head_names(text):
    """这份帮助里起行的长名（{名字: 它起行的那些行号}）。"""
    found = {}
    for number, line in enumerate((text or "").split("\n"), 1):
        match = ENTRY_LINE.match(line)
        if match:
            found.setdefault(match.group("name"), []).append(number)
    return found


def two_way(wanted, got, what):
    """双向：多出来的与少掉的都点名（判集合，不判顺序也不判措辞）。"""
    missing = sorted(set(wanted) - set(got))
    extra = sorted(set(got) - set(wanted))
    problems = []
    if missing:
        problems.append("%s: the declaration table has it and this reading does not: %s" % (what, missing))
    if extra:
        problems.append("%s: this reading has it and no declaration does: %s" % (what, extra))
    return problems


def table_problems(declared, stages):
    """每一段入口帮助里起行的长名 vs 声明表给那个入口的那一份（双向，两向各自点名）。

    **纯函数**：喂进去的是已经渲染好的文本，于是反证可以把一段**改坏**了再喂它 —— 同一个判定，
    不另抄一条。它判的是帮助与声明这两处**集合**的关系，不是任何一句措辞。
    """
    problems = []
    for name, _visibility, params in declared:
        if name not in stages:
            problems.append("the entry %r has no second stage rendered: this criterion cannot judge its "
                            "parameter table at all" % name)
            continue
        problems += two_way(params, [head.lstrip("-") for head in line_head_names(stages[name])],
                            "the parameter table of the entry %r" % name)
    return problems


def probe_argv(entry, params):
    """每条入口那一条探针：先给全它声明的每个名字（--名字=1 的形状），最后给控制名。

    值是 1 而不是夹具：解析期只看**名字**，值在派发那一步才被解释，而这条命令行在解析期就被拒了。
    """
    return [entry] + ["--%s=1" % param for param in params] + ["--%s=1" % CONTROL_PARAM]


def probe_reading(entry, params):
    """那个入口的探针读数（每入口一次，进程内记忆化）。判定由 taken_problems 负责。"""
    if entry not in PROBE_CACHE:
        argv = probe_argv(entry, params)
        PROBE_CACHE[entry] = (argv, run_gui(*argv))
    return PROBE_CACHE[entry]


def says_it_declares(blob):
    """一次拒绝里它自报的那一份声明，读成名字列表；读不到就是 None（这条臂失去了材料）。"""
    match = DECLARES_CLAUSE.search(blob)
    if match is not None:
        return [item.strip().lstrip("-") for item in match.group("names").split(",") if item.strip()]
    if DECLARES_NOTHING in blob:
        return []
    return None


def taken_problems(entry, params, argv, proc):
    """那条「全声明 + 控制名」探针的四条读数（缺一条就点名；每条各自有一条反证）。

      1. 退出码恰为 2（解析期拒绝 = 什么都没做）；
      2. 它停在**控制名**上：一旦停在某个已声明的名字上，那个名字就没有被收下 ⇒ 点它的名；
      3. 它自报的那一份声明 == 声明表给这个入口的那一份（双向）；
      4. 标准输出为空（解析期拒绝不许顺手印一屏结论）。

    判定只有这一份：正控与四条反证喂的都是它。
    """
    command = " ".join(argv)
    blob = flatten((proc.stdout or "") + (proc.stderr or ""))
    problems = []
    if proc.returncode != REFUSAL_EXIT:
        problems.append("%s: rc=%d, and a parse-time refusal is %d (%s)"
                        % (command, proc.returncode, REFUSAL_EXIT, blob))
    if proc.stdout:
        problems.append("%s: a refusal did nothing at all, yet stdout carries text: %s"
                        % (command, flatten(proc.stdout)))
    stopped = NO_PARAMETER.search(proc.stderr or "")
    if stopped is None:
        problems.append("%s: the refusal names no parameter, so nothing here says which name it stopped"
                        " at (%s)" % (command, blob))
    elif stopped.group("name").lstrip("-") != CONTROL_PARAM:
        problems.append("the entry %r does not take --%s, which the declaration table gives it: %s"
                        % (entry, stopped.group("name").lstrip("-"), blob))
    said = says_it_declares(proc.stderr or "")
    if said is None:
        problems.append("%s: this run cannot read the binary's own declared set of parameters out of that"
                        " refusal, so the two declarations cannot be reconciled (this arm lost its"
                        " material; it is not a verdict about any wording): %s" % (command, blob))
    else:
        problems += two_way(params, said, "the names the binary says the entry %r declares" % entry)
    return problems


def starts_with(line, name):
    match = ENTRY_LINE.match(line)
    return match is not None and match.group("name") == name


def doctored(proc, returncode=None, stdout=None, stderr=None):
    """一份读数**只动一样**（反证用）：其余三样原样带过来。"""
    return subprocess.CompletedProcess(
        list(getattr(proc, "args", ()) or ()),
        proc.returncode if returncode is None else returncode,
        proc.stdout if stdout is None else stdout,
        proc.stderr if stderr is None else stderr)


#: 假入口只活在**判据里**：它没有实现、不在注册表、不会进任何产品代码。它存在的唯一理由是让
#: 同一个双向判定对"声明里多出来一个入口"发红 —— 于是"加一条声明，两段帮助就自动带上它"
#: 是被钉着的，而不是被相信的。
FAKE_ENTRY = ("fake_probe", "Visible", ["made_up_param"])


class TheHelpNamesAreTheOnesTheBinaryTakesTest(unittest.TestCase):
    """方向一：帮助里起行的每个长名都在声明里（每段一份集合差）；第一段的全局 flag 各自一条探针。"""

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()
        cls.stage1, cls.stages = both_stages(cls.declared)

    def test_the_two_stages_are_not_empty(self):
        self.assertTrue(self.stage1.strip())
        self.assertGreaterEqual(len(self.stages), 8, "only %d entries rendered a second stage" % len(self.stages))

    def test_every_parameter_table_is_exactly_the_declared_set(self):
        #   两向都在这一条里：帮助多印了一个名字（"帮助对用户说了谎"）与帮助漏印了一个名字
        #   （"声明漂了、帮助没跟上"）都会被点名。它替代的是原先把每个名字各跑一遍的那条矩阵。
        problems = table_problems(self.declared, self.stages)
        self.assertEqual(problems, [],
                         "%d name(s) of the two help stages and of the declaration table disagree:\n%s"
                         % (len(problems), "\n".join(problems)))

    def test_every_global_flag_the_first_stage_prints_is_taken(self):
        #   第一段帮助里那些全局 flag 是一小撮固定的名字（不随入口表长大），所以一条一个探针。
        problems = []
        for name in sorted(line_head_names(self.stage1)):
            if not global_flag_taken(name.lstrip("-")):
                problems.append("the first-stage help starts a line with %s: the binary does not take it -- %s"
                                % (name, global_flag_note(name.lstrip("-"))))
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_control_name_itself_reads_as_not_accepted(self):
        #   反证的前提：上面那个读数**有分辨力**。控制组那个名字（谁都没声明过）必须读成"不收"，
        #   否则上面那一条对任何东西都是绿的。
        self.assertFalse(global_flag_taken(CONTROL_GLOBAL_NAME),
                         "the control %s reads as \"accepted\" => this criterion has no teeth" % CONTROL_GLOBAL)

    def test_a_name_put_back_into_the_help_is_red_and_names_it(self):
        #   反证（把票 07 那笔实测原样复现）：把一个**没有任何声明会比**的名字塞回一段入口帮助 ——
        #   那棵树上就是这样：--gizmo-dump 印在帮助里、二进制当场拒收，而旧判据是绿的。
        entry = self.declared[0][0]
        smuggled = "  --gizmo-dump <file.json>   a data path nobody parses anymore\n"
        broken = dict(self.stages)
        broken[entry] = smuggled + broken[entry]
        self.assertIn("--gizmo-dump", broken[entry])
        problems = table_problems(self.declared, broken)
        self.assertTrue(problems, "after putting --gizmo-dump back into the help this verdict is still green => it is vacuous")
        self.assertIn("gizmo-dump", " ".join(problems))
        self.assertIn(entry, " ".join(problems), "when it goes red it has to name which entry it is")

    def test_the_reading_is_not_vacuous(self):
        #   这一臂量的是"判据还读得到东西"：两段帮助里起行的长名要有一批、每个入口都渲染过一段，
        #   而且每个入口的那一条探针真的跑过（PROBE_CACHE 里那份读数就是证据）。
        heads = set(line_head_names(self.stage1))
        for text in self.stages.values():
            heads.update(line_head_names(text))
        self.assertGreaterEqual(len(heads), 20,
                                "only %d long names start a line across the two help stages => this criterion cannot see anything" % len(heads))
        self.assertGreaterEqual(len(PROBE_CACHE), len(self.declared),
                                "only %d entries were really probed but the declaration table has %d"
                                % (len(PROBE_CACHE), len(self.declared)))
        self.assertGreaterEqual(len(GLOBAL_CACHE), 2,
                                "only %d names of the first stage were really run" % len(GLOBAL_CACHE))


class TheDeclaredParametersAllStartALineTest(unittest.TestCase):
    """方向二：声明的每个名字都起一行，而且那条入口真的收它。"""

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()
        cls.stage1, cls.stages = both_stages(cls.declared)

    def test_each_entry_takes_every_name_it_declares(self):
        #   每个入口**一条**探针（见 taken_problems 那四条读数）：它替代的是原先把每个名字各跑一次
        #   二进制的那条矩阵。
        problems = []
        for entry, _visibility, params in self.declared:
            argv, proc = probe_reading(entry, params)
            problems += taken_problems(entry, params, argv, proc)
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_declared_visible_set_is_exactly_the_first_stage_list(self):
        #   票面的第一条清单也顺带在这里判：声明里的可见集合 == 第一段清单（双向）。
        #   每一段帮助都由那张声明渲染，所以这条判的是"帮助没有手抄第二份名单"。
        visible = {name for name, visibility, _params in self.declared if visibility == "Visible"}
        problems = two_way(visible, set(listed_entries(self.stage1)),
                           "the first-stage list (every visible entry has to be in it, every internal entry must not be in it)")
        self.assertEqual(problems, [], "%s" % problems)

    def test_dropping_one_parameter_from_a_rendered_table_is_red_and_names_it(self):
        #   反证（集合差那一向）：把渲染出来的那一行摘掉之后，同一个判定必须点名它。
        checked = 0
        for entry, _visibility, params in self.declared:
            if not params:
                continue
            victim = params[0]
            trimmed = dict(self.stages)
            trimmed[entry] = "\n".join(line for line in self.stages[entry].split("\n")
                                       if not starts_with(line, "--" + victim))
            problems = table_problems(self.declared, trimmed)
            checked += 1
            self.assertTrue(problems, "entry %s: the two-way verdict is still green after dropping %s => it is vacuous"
                            % (entry, victim))
            self.assertIn(victim, " ".join(problems))
        self.assertGreaterEqual(checked, 8, "only %d entries were walked, the traversal did not cover them all" % checked)

    def test_the_probe_reading_goes_red_on_each_of_its_four_readings(self):
        #   反证（探针那一向）：拿**真读数**逐样改一样，同一个判定必须红并点名 —— 四条读数一条都不许
        #   空转。每一样只动一个字段，所以红的成因不会被别的字段盖住。
        #   材料取 screenshot 的真读数：它声明了两个名字，所以「它自报的声明少了一个」那一臂有东西可动。
        found = [own for name, _visibility, own in self.declared if name == "screenshot"]
        self.assertEqual(len(found), 1, "the entry this counter-evidence is built on is gone from the table")
        entry, params = "screenshot", found[0]
        self.assertGreaterEqual(len(params), 2, "this counter-evidence needs an entry with two declared names")
        argv, proc = probe_reading(entry, params)
        self.assertEqual(taken_problems(entry, params, argv, proc), [],
                         "this counter-evidence starts from a red reading => it has no material")

        ran = taken_problems(entry, params, argv, doctored(proc, returncode=0))
        self.assertEqual(len(ran), 1, "only the exit code moved, so exactly one reading may go red: %s" % ran)
        self.assertIn("rc=0", " ".join(ran))

        chattered = taken_problems(entry, params, argv, doctored(proc, stdout="half a screen of conclusions\n"))
        self.assertEqual(len(chattered), 1, "%s" % chattered)
        self.assertIn("stdout", " ".join(chattered))

        drifted = (proc.stderr or "").replace("--" + ", --".join(params), "--" + params[0])
        self.assertNotEqual(drifted, proc.stderr, "the declares clause is not where this arm looks for it")
        shifted = taken_problems(entry, params, argv, doctored(proc, stderr=drifted))
        self.assertTrue(shifted, "after the binary stops saying it declares %r this verdict is still green => it is vacuous"
                        % params[1])
        self.assertIn(params[1], " ".join(shifted))

        stopped = (proc.stderr or "").replace("has no parameter --" + CONTROL_PARAM,
                                              "has no parameter --" + params[0])
        self.assertNotEqual(stopped, proc.stderr, "the refusal subject is not where this arm looks for it")
        wrong = taken_problems(entry, params, argv, doctored(proc, stderr=stopped))
        self.assertTrue(wrong, "after the binary stops at a declared name this verdict is still green => it is vacuous")
        self.assertIn(params[0], " ".join(wrong))
        self.assertNotIn(CONTROL_PARAM, " ".join(wrong), "the wrong name went red, not the one that was moved")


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
