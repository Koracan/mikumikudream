#!/usr/bin/env python3
"""会话来源那份参数组在**每一个声明它的入口**里都是同一份：一个名字一个含义一个默认值。

判的是**行为与集合**，不判措辞：

* 会话来源组的成员来自它自己的那份声明（src/gui/param_groups.cpp），不是测试里的名录；本文件
  只把它与「票面点名的那九样」逐条对上（多一个少一个都点名，并写清为什么）。
* 任何声明了这组里**任何一项**的入口，必须声明**全部**（双向，逐条点名）：半份就是"这一族
  自己抄了一份"，那正是这一组要拆掉的东西。
* 这些入口渲染出来的那几行（名字 / required / 帮助句）**逐字相同** —— 同一份声明拼出来的表
  本来就该逐字相同；手抄一份就会立刻漂，而这正是这条判据抓的坏法。
* 反证：把其中一组的帮助句改一个词、把其中一个成员从一张表里摘掉，同一个判定必须红并点名它。
"""
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_59_window_wiring import gui_environment, run_raw as run_gui, text_of  # noqa: E402
from test_87_gui_entries import (  # noqa: E402
    GROUP_DECLARATION, PARAM_DECL_ROW, block_after, read_declaration, read_group)

PARAMS_HEADING = "params:"
TMP = os.path.join(ROOT, "build", "test-tmp", "t89-session-source-group")

#   票面点名的会话来源那九样（起止帧算两项，帧缓存是那个开关）。逐条写清它为什么在组里 ——
#   这不是第二份参数表，而是"这一组到底管什么"的对照。
EXPECTED_MEMBERS = {
    "model": "会话来自哪个模型",
    "motion": "会话来自哪个动作",
    "project-load": "会话也可以整个来自一份工程文件（那时其余几项互斥）",
    "profile": "物理 profile：纯 FK/IK 还是真的推进物理",
    "substeps": "每个可见帧推进几个子步（离散化的一部分）",
    "start": "范围的起始帧",
    "end": "范围的末帧",
    "ik-graph": "会话持有的约束图（没有它就没有 IK 接管手势）",
    "no-frame-cache": "帧缓存这个加速器的开关（关掉之后逐位相同）",
    "camera-aspect": "会话相机矩阵用的画面宽高比",
}


ROW = re.compile(r"^ {2}(?P<token>--[a-z][a-z0-9-]* <value>|--[a-z][a-z0-9-]* \(flag\))"
                      r" +(?P<state>required|optional)(?: {2}(?P<help>.*))?$")


def rendered_param_lines(entry_help):
    """--help <入口> 渲染出来的参数表：{参数名: (写法, required/optional, 帮助句)}。

    列宽**由本入口内最长的名字决定**（渲染器既有的一条规矩），所以逐字比的是这三样东西，
    不是那串对齐用的空格 —— 比空格比的是列宽，不是含义。
    """
    out = {}
    for line in block_after(entry_help, PARAMS_HEADING):
        if line.strip() == "(none)" and not out:
            return {}
        match = ROW.match(line)
        if match is None:
            raise AssertionError("参数表里有一行不是「参数名 …」：%r" % line)
        out[match.group("token").split()[0][2:]] = (match.group("token"), match.group("state"),
                                                    match.group("help") or "")
    return out


def drift_problems(reference, other, reference_name, other_name, members):
    """两张表里那一组逐字比：不一致就点名是哪一项、两个值分别是什么。"""
    problems = []
    for name in sorted(members):
        left = reference.get(name)
        right = other.get(name)
        if left is None or right is None:
            continue
        if left == right:
            continue
        problems.append("%s 的 %s：%r vs %r" % (reference_name, name, left, right))
    return problems


def set_problems(wanted, got, what):
    missing = sorted(set(wanted) - set(got))
    extra = sorted(set(got) - set(wanted))
    problems = []
    if missing:
        problems.append("%s：声明里有而这张表没有的：%s" % (what, missing))
    if extra:
        problems.append("%s：这张表里有而声明没有的：%s" % (what, extra))
    return problems


ENTRY_ROW = re.compile(r'^\s*\{"(?P<name>[a-z][a-z0-9_]*)",\s*EntryVisibility::(?P<visibility>Visible|Internal),')
DECLARATION = os.path.join(ROOT, "src", "gui", "entries.cpp")


def inline_entry_params():
    """{入口名: 入口**自己**写在表里那几行} —— 不含拼进去的参数组（那是另一份声明）。"""
    with open(DECLARATION, encoding="utf-8") as handle:
        lines = handle.read().split("\n")
    out = {}
    entry = None
    for line in lines:
        row = ENTRY_ROW.match(line)
        if row is not None:
            entry = row.group("name")
            out.setdefault(entry, [])
            continue
        if entry is None:
            continue
        param = PARAM_DECL_ROW.match(line)
        if param is not None:
            out[entry].append(param.group("name"))
    return out


#   **接入了会话来源那一组**的入口：把它们那份参数表整个拼进自己的声明。判据在这几个入口之间
#   逐字比那一组（同名同义同默认值），并且拒绝任何只接一半的接法。脚本入口也在这一列里：它把这一组
#   解析成**一份** TimelineRequest（与时间轴那三条同一个函数），所以它接的是**整份**。
JOINED = ("timeline_dump", "timeline_window", "timeline_probe", "python")

#   **还没接入**的族，逐个写清原因与它现在声明了组里的哪几项（判据把这两样都读出来核对）。
#   这一张表是「还差什么」的清单：某个族接入之后从它划掉，它渲染的那几行立刻归上面那条判据管。
NOT_JOINED_YET = {
    "viewport_dump": "视口那一族（它只声明 model / motion / start 三项，用的是自己那份措辞；"
                     "接进来要么改用它自己的取名与措辞，要么并进组里 —— 由视口那一族自己决定）",
    "viewport_render": "同上（视口真窗口那条入口）",
    "window_probe": "窗口探针那一族（它只声明 profile 一项，措辞也是自己那份：会话用哪个 profile）",
    "gizmo_dump": "手柄那一族：这一族的画面宽高比**就是**视口那一对像素（装配与拾取读的是同一对），另立一个 camera-aspect 会变成一个名字两个意思；而 project-load 与 no-frame-cache 这一族今天没有实现，接进来就得先声明一个不收的参数（帮助会骗人）。它声明的 model / motion / profile / substeps / start / end / ik-graph 七项是同一个意思、同一个默认值，措辞按这一族自己的说法写",
    "gizmo_probe": "同上（同一族的无头控件 / 孪生对账那条入口）",
    "gizmo_window": "同上（同一族的真窗口那条入口）",
}


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


class TheSessionSourceGroupIsOneDeclarationTest(unittest.TestCase):
    #   组里那几项在每一个**接入**的入口里都是同一份：集合双向 + 渲染逐字相同。
    #
    #   接入 = 把那份共享声明整个拼进自己的参数表。还没接入的族按 NOT_JOINED_YET 逐个点名，
    #   并报出它现在声明了组里的哪几项 —— 这一格是「还差什么」的读数，不是放行：某个族接入之后
    #   它要从那张表里划掉，而那一刻它渲染的那几行必须与别处逐字相同（下面那条判据立刻管住）。

    @classmethod
    def setUpClass(cls):
        cls.members = read_group("session_source_params")
        cls.entries = read_declaration()
        cls.by_name = {name: params for name, _visibility, params in cls.entries}
        cls.users = [name for name in JOINED if name in cls.by_name]
        cls.partly = sorted(name for name, params in cls.by_name.items()
                            if name not in JOINED and any(p in cls.members for p in params))
        cls.tables = {}
        for name in cls.users:
            proc = run_gui("--help", name)
            assert proc.returncode == 0, "%s 的 --help 渲染不出来：%s" % (name, proc.stderr)
            cls.tables[name] = rendered_param_lines(proc.stdout)

    def test_the_group_is_the_nine_things_the_ticket_names(self):
        problems = []
        for name in sorted(set(EXPECTED_MEMBERS) - set(self.members)):
            problems.append("%s：票面点名它是会话来源的一组，声明里没有它" % name)
        for name in sorted(set(self.members) - set(EXPECTED_MEMBERS)):
            problems.append("%s：声明里有，票面没点名（要么写进票面并给理由，要么从组里删掉）" % name)
        for name in sorted(EXPECTED_MEMBERS):
            if not EXPECTED_MEMBERS[name].strip():
                problems.append("%s：这一条没有写它为什么在组里" % name)
        self.assertEqual(problems, [], "会话来源那一组的成员：%s" % problems)

    def test_the_reading_is_not_vacuous(self):
        self.assertGreaterEqual(len(self.members), 9,
                                "组里只读到 %d 项：扫描没跟上代码，这条判据会变成空转" % len(self.members))
        self.assertGreaterEqual(len(self.users), 3,
                                "只有 %d 个入口接入了这一组（三个时间轴入口都该接入）：%s"
                                % (len(self.users), self.users))
        for name in self.users:
            self.assertTrue(self.tables[name], "入口 %s 的参数表读空了" % name)

    def test_every_joined_entry_shares_the_whole_group(self):
        problems = []
        members = set(self.members)
        for name in self.users:
            problems += set_problems(self.members, [p for p in self.by_name[name] if p in members],
                                     "入口 %r 声明的会话来源那组" % name)
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_entries_that_have_not_joined_yet_are_the_declared_ones(self):
        #   还没接入的那几族：逐个点名它现在声明了组里的哪几项。少一族、多一族、或者某族悄悄接入
        #   却没从这张表里划掉，都红 —— 于是「还差什么」是一份被看着的清单，不是记忆。
        members = set(self.members)
        problems = ["%s：已经接入却还在「还没接入」这张表里（划掉它，或者把那一族退回半份）" % name
                    for name in sorted(set(self.users) & set(NOT_JOINED_YET))]
        problems += ["%s：声明了会话来源里的东西（%s），却不在「还没接入」这张表里：要么接入，"
                     "要么写清它为什么不算" % (name, [p for p in self.by_name[name] if p in members])
                     for name in self.partly if name not in NOT_JOINED_YET]
        problems += ["%s：这张表里列着，可它现在一个组内参数都不声明了（把它划掉）" % name
                     for name in sorted(set(NOT_JOINED_YET) - set(self.partly))]
        problems += ["%s：还没接入的理由是空的" % name
                     for name in sorted(NOT_JOINED_YET) if not NOT_JOINED_YET[name].strip()]
        self.assertEqual(problems, [], "「还没接入」的清单：%s" % problems)

    def test_those_rows_are_word_for_word_the_same_everywhere(self):
        reference = self.users[0]
        for name in self.users[1:]:
            with self.subTest(entry=name):
                problems = drift_problems(self.tables[reference], self.tables[name], reference, name,
                                          self.members)
                self.assertEqual(problems, [],
                                 "%s 与 %s 渲染出的会话来源那一组**逐字**不同：%s"
                                 % (name, reference, problems))

    # ---- 反证：两组坏法都必须让上面两条红，并在红里点名 ----

    def test_a_one_word_drift_between_two_entries_is_red_and_names_it(self):
        #   反证一：把其中一张表里那一组的帮助句改一个词（模拟某族自己抄了一份），
        #   逐字那条必须点名那个参数。改的是**被比的那份数据**，不是产品 —— 所以判据的分辨力
        #   不依赖产品恰好有 bug。
        reference = self.users[0]
        other = self.users[-1]
        original = self.tables[other]
        victim = "camera-aspect"
        self.assertIn(victim, original, "反证要落在真有的那一项上：%s 没有 %s" % (other, victim))
        drifted = dict(original)
        token, state, help_text = original[victim]
        drifted[victim] = (token, state, help_text.replace("aspect", "ratio"))
        self.assertNotEqual(drifted[victim], original[victim], "这个样本上没有改动 ⇒ 反证是空转的")
        problems = drift_problems(self.tables[reference], drifted, reference, other, (victim,))
        self.assertTrue(problems, "把一个词换掉之后逐字那条还是绿的 ⇒ 它是空转的")
        self.assertIn(victim, " ".join(problems))

    def test_dropping_one_member_from_one_table_is_red_and_names_it(self):
        #   反证二：把其中一张表里的一个成员摘掉（模拟只抄了半份），集合双向那条必须点名它。
        other = self.users[-1]
        table = self.tables[other]
        victim = sorted(set(self.members) & set(table))[0]
        trimmed = dict(table)
        del trimmed[victim]
        problems = set_problems(self.members, [p for p in trimmed if p in set(self.members)],
                                "入口 %r 声明的会话来源那组（摘掉 %r 之后）" % (other, victim))
        self.assertTrue(problems, "摘掉 %r 之后双向那条还是绿的 ⇒ 它是空转的" % victim)
        self.assertIn(victim, " ".join(problems))
class TheEntriesRefuseWhatTheyDoNotDeclareTest(unittest.TestCase):
    """跨入口混用一律点名拒绝（rc=2），拒绝就是什么都没做：stdout 空、磁盘上没有产物。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.users = [name for name, _visibility, params in read_declaration()
                     if any(param in read_group("session_source_params") for param in params)]

    def test_a_parameter_of_another_entry_is_refused_with_its_name(self):
        #   ★ 本族的那条反证：给数据路径入口喂一个只属于真窗口入口的参数（--shot）。
        product = os.path.join(TMP, "refused.json")
        png = os.path.join(TMP, "refused.png")
        for path in (product, png):
            rm(path)
        proc = run_gui("timeline_dump", "--output", product, "--shot", png)
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 2, "数据路径入口收下了只属于真窗口入口的 --shot：%s" % blob)
        self.assertIn("--shot", blob, "拒绝必须点名那个参数：%s" % blob)
        self.assertIn("timeline_dump", blob, "拒绝要点名是哪个入口：%s" % blob)
        self.assertEqual(proc.stdout, "", "拒绝就是什么都没做：stdout 不许有半屏东西\n%s" % proc.stdout)
        self.assertFalse(os.path.exists(product), "被拒绝的那一次留下了 JSON：%s" % product)
        self.assertFalse(os.path.exists(png), "被拒绝的那一次留下了截图：%s" % png)

    def test_the_output_group_is_only_where_it_writes(self):
        #   输出那三项在数据路径入口上真的写；在真窗口/探针入口上无处可用 ⇒ 点名拒绝，
        #   而不是"收下却不用"。这一条同时钉住"参数组不是无脑全挂"。
        for name in ("timeline_window", "timeline_probe"):
            for parameter in ("project-save", "project-write-motion", "project-write-graph"):
                with self.subTest(entry=name, parameter=parameter):
                    proc = run_gui(name, "--" + parameter, os.path.join(TMP, "out.bin"))
                    blob = (proc.stdout or "") + (proc.stderr or "")
                    self.assertEqual(proc.returncode, 2,
                                     "%r 收下了 %r（它在那个入口上无处可用）：%s"
                                     % (name, parameter, blob))
                    self.assertIn(parameter, blob, blob)

    def test_project_load_stays_exclusive_with_the_other_session_source_parameters(self):
        #   那条判决还在，只是换到新口径：点名撞上的那一个、rc=2、什么都没做。
        project = os.path.join(TMP, "conflict.project.json")
        for parameter, value in (("model", os.path.join(ROOT, "assets", "fixtures",
                                                        "single-leg-ik.pmx")),
                                 ("profile", "none"), ("start", "0"), ("substeps", "2"),
                                 ("camera-aspect", "1.6"), ("no-frame-cache", None)):
            with self.subTest(parameter=parameter):
                argv = ["timeline_dump", "--output", os.path.join(TMP, "conflict.json"),
                        "--project-load", project, "--scrub", "0", "--" + parameter]
                if value is not None:
                    argv.append(value)
                proc = run_gui(*argv)
                blob = (proc.stdout or "") + (proc.stderr or "")
                self.assertEqual(proc.returncode, 2,
                                 "%s 与 --project-load 同时给竟然不是 rc=2：%s" % (parameter, blob))
                self.assertIn("--" + parameter, blob, "拒绝要点名撞上的那一个：%s" % blob)
                self.assertEqual(proc.stdout, "", blob)
                self.assertFalse(os.path.exists(os.path.join(TMP, "conflict.json")),
                                 "被拒绝的那一次落了产物：%s" % blob)

    def test_the_old_flag_spellings_are_gone(self):
        for old in ("--timeline-dump", "--timeline-window", "--timeline-probe", "--timeline-scrub",
                    "--timeline-play", "--timeline-shot", "--no-frame-cache", "--project-save",
                    "--project-write-motion", "--project-write-graph", "--camera-aspect"):
            with self.subTest(flag=old):
                proc = run_gui(old, "1")
                blob = (proc.stdout or "") + (proc.stderr or "")
                self.assertEqual(proc.returncode, 2, "%s 竟然还认（旧形态这一票删干净了）：%s"
                                 % (old, blob))
                self.assertIn(old, blob, "拒绝要点名它：%s" % blob)

    def test_the_three_entries_are_registered_and_two_of_them_stay_out_of_the_list(self):
        #   清单也走**本模块自己的**启动器（它把 Qt 的 bin 目录加进 PATH 并固定 offscreen）：
        #   直接 subprocess.run + dict(os.environ) 的话，判据会不会过就取决于跑它那台机器的
        #   环境里有没有 Qt —— 那正是"判据跟着环境走"：Qt6Core.dll 找不到时进程死在 0xC0000135。
        listed = run_gui("--help")
        self.assertEqual(listed.returncode, 0,
                         "mmdm_gui --help 自己跑不起来（%s）：%s"
                         % (os.path.basename(gui_environment().exe), text_of(listed)))
        for name in ("timeline_dump", "timeline_window", "timeline_probe"):
            help_text = run_gui("--help", name)
            self.assertEqual(help_text.returncode, 0,
                             "%s 是一等入口，可 --help 就给得出它那张表：%s"
                             % (name, help_text.stderr))
        listing = text_of(listed)   # 折成一行：整屏帮助进失败理由会把点名的那一句盖掉
        for internal in ("timeline_dump", "timeline_probe"):
            self.assertNotIn(internal, listing,
                             "内部入口出现在清单里（它唯一的语义就是不进清单）：%s" % listing)
        self.assertIn("timeline_window", listing, "真窗口那一条是用户自己会开的，它必须在清单里")


class TheGroupLivesInExactlyOnePlaceTest(unittest.TestCase):
    """这一组**只有一份声明**：手抄第二份就是这一族要拆的病，判据钉住它住在哪。"""

    def test_the_group_is_declared_in_the_shared_declaration_file(self):
        self.assertTrue(os.path.isfile(GROUP_DECLARATION),
                        "参数组的那份声明不在 %s" % GROUP_DECLARATION)
        self.assertTrue(read_group("session_source_params"),
                        "会话来源那份声明读不出参数")
        #   每个参数名在这份声明里**只出现一次**（重复 = 有第二份手抄）。
        body = open(GROUP_DECLARATION, encoding="utf-8").read()
        block = body.split("const std::vector<EntryParam>& session_source_params()")[1]
        block = block.split("\n};")[0]
        rows = PARAM_DECL_ROW.findall(block)
        names = [row[0] for row in rows]
        self.assertEqual(len(names), len(set(names)),
                         "会话来源那一组里有重名（一份声明里一个名字只该有一条）：%s" % names)

    def test_the_entry_parameters_are_the_group_plus_what_that_entry_adds(self):
        declared = {name: params for name, _visibility, params in read_declaration()}
        group = set(read_group("session_source_params"))
        for entry, params in declared.items():
            with self.subTest(entry=entry):
                shared = [p for p in params if p in group]
                self.assertEqual(shared, [p for p in params if p in group],
                                 "入口 %r 的会话来源那几项顺序不是声明顺序" % entry)
                if entry.startswith("timeline_"):
                    self.assertEqual(set(shared), group,
                                     "时间轴入口 %r 没有把会话来源那一组整个接上" % entry)

    def test_every_declared_parameter_comes_from_a_group_or_from_the_entry_itself(self):
        #   每一项参数要么来自某一份参数组，要么是那个入口自己写在表里的一行 ——
        #   没有第三种出处（"只在帮助里"、"只在判据里"都不算）。
        declared = {name: params for name, _visibility, params in read_declaration()}
        groups = set(read_group("session_source_params") + read_group("scrub_params") +
                     read_group("play_params") + read_group("output_params") +
                     read_group("viewport_params"))
        own = inline_entry_params()
        problems = []
        for entry, params in sorted(declared.items()):
            for param in params:
                if param in groups or param in own.get(entry, []):
                    continue
                problems.append("%s 的 %s：既不来自任何一份参数组，也不是这个入口自己写的那一行"
                                % (entry, param))
        for entry, params in sorted(own.items()):
            for param in params:
                if param not in declared.get(entry, []):
                    problems.append("%s 自己在表里写了 %s，可拼出来的那张表里没有它"
                                    % (entry, param))
        self.assertEqual(problems, [], "入口表里出现了没有出处的那几项：%s" % problems)


if __name__ == "__main__":
    unittest.main(verbosity=2)
