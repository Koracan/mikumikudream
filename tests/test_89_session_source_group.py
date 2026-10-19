#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_59_window_wiring import gui_environment, run_raw as run_gui, text_of  # noqa: E402
from test_14_viewport import run_cli  # noqa: E402
# 帮助页先过成形检查（唯一实现在 api_json_support），短读具名抛出，少一行只可能是产品
from api_json_support import entry_listing_text, entry_page_text, operator_page_text  # noqa: E402

import tmp_root

PARAMS_HEADING = "params:"
LIST_HEADING = "entries:"
TMP = tmp_root.tmp_dir("t89-session-source-group")

TIERS = ("session_source_params", "session_range_params", "session_load_params")

EXPECTED_MEMBERS = {
    "model": ("session_source_params", "会话来自哪个模型"),
    "motion": ("session_source_params", "会话来自哪个动作"),
    "start": ("session_source_params", "范围的起始帧"),
    "profile": ("session_range_params", "物理 profile：纯 FK/IK 还是真的推进物理"),
    "substeps": ("session_range_params", "每个可见帧推进几个子步（离散化的一部分）"),
    "end": ("session_range_params", "范围的末帧"),
    "ik-graph": ("session_range_params", "会话持有的约束图（没有它就没有 IK 接管手势）"),
    "project-load": ("session_load_params", "会话也可以整个来自一份工程文件（那时其余几项互斥）"),
    "preview": ("session_load_params", "世界的起点：导出预览从起始帧连续跑到你那一帧，实时预览从当前状态继续"),
    "no-frame-cache": ("session_load_params", "帧缓存这个加速器的开关（关掉之后逐位相同）"),
    "camera-aspect": ("session_load_params", "会话相机矩阵用的画面宽高比"),
}

JOINED = {
    "session_source_params": ("python", "timeline_window", "timeline_probe",
                              "viewport_render", "gizmo_probe", "gizmo_window"),
    "session_range_params": ("python", "timeline_window", "timeline_probe",
                             "gizmo_probe", "gizmo_window"),
    "session_load_params": ("python", "timeline_window", "timeline_probe"),
}

NOT_JOINED_YET = {
    "window_probe": "它实现了第 2 层里的 --profile（整行读那份共享声明，所以这一句与别处**逐字相同**，"
                    "那句话没有豁免），但这一层还有 substeps / end / ik-graph 三项它没有实现 ⇒ 接不了整层。"
                    "豁免的是「整层」，不是那句话：接进来就得声明三个它不接受的参数。第 1 层与第 3 层它一"
                    "项都不声明（它不建会话），见 NOT_A_TIER。",
    "gizmo_probe": "它实现了第 3 层里的 --preview（整行读那份共享声明，所以那一行与时间轴那一族"
                   "**逐字相同**）：这一族每条入口各自开一个会话，世界从哪开始真的流到世界里去了。"
                   "同一层还有 project-load / no-frame-cache / camera-aspect 三项它没有实现（它的宽高比就是"
                   "--viewport-size 那一对像素）⇒ 接不了整层。豁免的是「整层」，不是那一行。",
    "gizmo_window": "同上（同一族的真窗口那一条：它也开自己的会话，也收 --preview）。",
}

NOT_A_TIER = {
    ("viewport_render", "session_range_params"):
        "视口只看一帧（--start 到 --frame）：没有末帧，也不读 profile / 子步 / 约束图。接进来就得"
        "声明四个它不接受的参数，帮助会骗人。",
    ("viewport_render", "session_load_params"):
        "同上（真窗口渲染那一条也只是装配一帧：它不建会话、不建世界；宽高比也来自那一对像素）。",
    ("window_probe", "session_source_params"):
        "它不建会话：模型 / 动作 / 起始帧三项对它无处可用。",
    ("window_probe", "session_load_params"):
        "同上：工程装载 / 帧缓存 / 相机宽高比 / 世界从哪开始这几项都住在会话装载那条路上，窗口探针没有那条路。",
}

NO_MODEL_VERDICT = {
    "viewport_render": ("refused",
                        "真窗口渲染是先装配再画，没有模型就没什么可画的 ⇒ 点名拒绝、什么都没做。"),
    "gizmo_probe": ("judged_no",
                    "这一族把「为什么红」写进那份 JSON 报告（它就是字据），所以它跑了、判否 ⇒ rc=1，"
                    "不是拒绝：那份 JSON 已经落盘了（无头孪生那条路）。"),
    "gizmo_window": ("judged_no", "同上（真窗口那条路：会话装不起来就判否，而不是拒绝）。"),
    "timeline_probe": ("runs",
                       "这一条驱动的是时间轴控件，没有会话时它如实报 has_session=0，跑完判过。"),
    "python": ("runs", "脚本入口的会话可以没有模型，脚本自己决定要什么。"),
    "timeline_window": ("window",
                        "这一条打开真窗口等人（不给 --shot 时它一直待在事件循环里），所以本判据不真跑它；"
                        "它把模型收为可选，与 timeline_probe / python 同一理由：真窗口那一条不报告摘要。"),
}

READINGS = ("timeline_dump", "viewport_dump", "gizmo_dump")
READING_JOINED = {
    "timeline_dump": ("session_source_params", "session_range_params", "session_load_params"),
    "viewport_dump": ("session_source_params",),
    "gizmo_dump": ("session_source_params", "session_range_params"),
}
READING_PARTLY = {
    ("gizmo_dump", "session_load_params"):
        "它收下了这一层里的 --preview（世界从哪开始：这条读数自己开一个会话，那一档真的流到世界里"
        "去了），另外三项（工程装载 / 帧缓存 / 相机宽高比）它没有实现 —— 它的宽高比就是 --viewport-size"
        " 那一对像素 ⇒ 接不了整层。豁免的是「整层」，不是那一行。",
}
READING_NOT_A_TIER = {
    ("viewport_dump", "session_range_params"):
        "这条读数只看一帧（--start 到 --frame）：没有末帧，也不读 profile / 子步 / 约束图。接进来就得"
        "声明四个它不接受的参数，帮助会骗人。",
    ("viewport_dump", "session_load_params"):
        "它**只装配一帧**：连会话都不开（没有 TimelineSession、也没有要建的世界），所以「世界从哪开始」"
        "在它那里无处可用 —— 声明它就是声明一个自己用不到的参数（本仓明令禁止）。同一层的工程装载与"
        "帧缓存也没有实现；它的画面宽高比就是 --viewport-size 那一对像素。",
}
READING_NO_MODEL_VERDICT = {
    "viewport_dump": ("refused",
                      "没有模型就装不出场景，而它跑的任何一步都在装配之前 ⇒ 点名拒绝、什么都没做。"),
    "timeline_dump": ("refused",
                      "这一条报告的摘要全部来自求值器自己的蒙皮，而它也接受 --project-load（同一份会话的"
                      "另一个来源）⇒ 没有模型也没有数据时点名拒绝。"),
    "gizmo_dump": ("judged_no",
                   "这一条把「为什么红」写进那份 JSON 报告（它就是字据），所以它跑了、判否 ⇒ rc=1，"
                   "不是拒绝：那份 JSON 已经落盘了。"),
}
READING_TAIL = {
    "viewport_dump": (),
    "timeline_dump": ("--scrub", "0"),
    "gizmo_dump": ("--op", "select:1"),
}

ROW = re.compile(r"^ {2}(?P<token>--[a-z][a-z0-9-]* <value>|--[a-z][a-z0-9-]* \(flag\))"
                  r" +(?P<state>required|optional)(?: {2}(?P<help>.*))?$")

LIST_NAME_ROW = re.compile(r"^ {2}(?P<name>[a-z][a-z0-9_]*)$")


def block_after(text, heading):
    """帮助页里 heading 这一段之后的行，遇到第一个空行为止：本模块只读产品打出来的帮助页。"""
    lines = (text or "").split("\n")
    if heading not in [line.strip() for line in lines]:
        raise AssertionError("this help page carries no %r section: %s" % (heading, (text or "")[:2000]))
    at = [position for position, line in enumerate(lines) if line.strip() == heading][0]
    out = []
    for line in lines[at + 1:]:
        if not line.strip():
            break
        out.append(line)
    return out


def rendered_param_lines(entry_help):
    out = {}
    for line in block_after(entry_help, PARAMS_HEADING):
        if line.strip() == "(none)" and not out:
            return {}
        match = ROW.match(line)
        if match is None:
            raise AssertionError("a row of the parameter table is not 'name ...': %r" % line)
        out[match.group("token").split()[0][2:]] = (match.group("token"), match.group("state"),
                                                    match.group("help") or "")
    return out


def first_difference(left, right):
    for index, pair in enumerate(zip(left, right)):
        if pair[0] != pair[1]:
            return index + 1
    return min(len(left), len(right)) + 1


def drift_problems(reference, other, reference_name, other_name, members):
    problems = []
    for name in sorted(members):
        left = reference.get(name)
        right = other.get(name)
        if left is None or right is None or left == right:
            continue
        problems.append("%s renders %s and %s **not word for word identical**: writing/state/help text %r vs %r, "
                        "from character %d onward it drifts"
                        % (other_name, name, reference_name, left, right,
                           first_difference(left, right)))
    return problems


def set_problems(wanted, got, what):
    missing = sorted(set(wanted) - set(got))
    extra = sorted(set(got) - set(wanted))
    problems = []
    if missing:
        problems.append("%s: in the declaration but not in this table: %s" % (what, missing))
    if extra:
        problems.append("%s: in this table but not in the declaration: %s" % (what, extra))
    return problems


RENDERED = {}


def rendered_table(name):
    """这个入口自己的帮助页声明的参数表：产品自报的读数，判据不打开 src/ 下的任何文件。"""
    if name not in RENDERED:
        proc = run_gui("--help", name)
        if proc.returncode != 0:
            raise AssertionError("cannot render the --help of the entry %r (%s): the name lists of this"
                                 " criterion have fallen behind the program, so the verdict would spin"
                                 " on nothing" % (name, text_of(proc)))
        RENDERED[name] = rendered_param_lines(entry_page_text(proc, name))
    return RENDERED[name]


def candidate_entries():
    """本模块点得到名字的那些入口：本模块那几张名单上写下的名字。

    名单之外还有没有别的入口，这里判不了：程序的 --help 只列可见的那些，而把每一个都问一遍是
    一次窗口冷启一份账单（本模块的窗口预算是按字节相同的命令算一份的）。所以「每一个入口」这一层
    覆盖换成了「本模块写过名字的每一个入口」—— 少掉的是没人写下名字的那些。"""
    names = set(NO_MODEL_VERDICT) | set(NOT_JOINED_YET) | {name for name, _tier in NOT_A_TIER}
    for tier in TIERS:
        names |= set(JOINED[tier])
    return sorted(names)


def all_entry_params():
    return {name: list(rendered_table(name)) for name in candidate_entries()}


def one_sentence_per_member(tables):
    rows = {}
    for name in sorted(tables):
        for member, row in sorted(tables[name].items()):
            rows.setdefault(member, []).append((name, row))
    problems = []
    for member, pairs in sorted(rows.items()):
        reference_name, reference = pairs[0]
        for name, row in pairs[1:]:
            problems += drift_problems({member: reference}, {member: row}, reference_name,
                                       name, (member,))
    return problems


def members_of(tier):
    """这一层有哪几个参数：本模块自己那份带理由的名单（资产），不是从源码里抄的。"""
    return [member for member, (mine, _reason) in sorted(EXPECTED_MEMBERS.items()) if mine == tier]


def declared_of(name, declared=None):
    params = (declared if declared is not None else all_entry_params()).get(name)
    return list(params or [])


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def takes_value(entry, member):
    """那个参数在那个入口的帮助页上是要一个值还是一个开关：行形 `--x <value>` 对 `--x (flag)`。
    这个入口不声明它时带一个值去问：它照样会因为不认识这个名字而拒绝，并点名它。"""
    row = rendered_table(entry).get(member)
    if row is None:
        return True
    return row[0].endswith("<value>")


def argv_for(member, eats_value):
    return ["--" + member, "1"] if eats_value else ["--" + member]


class TheSessionSourceIsOneDeclarationTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.members = {tier: members_of(tier) for tier in TIERS}
        cls.by_name = all_entry_params()
        cls.joined = {tier: [name for name in JOINED[tier] if name in cls.by_name] for tier in TIERS}
        cls.partly = sorted(name for name, params in cls.by_name.items()
                            if any(0 < len(set(params) & set(cls.members[tier])) < len(cls.members[tier])
                                   for tier in TIERS))
        cls.tables = {}
        for tier in TIERS:
            for name in cls.joined[tier]:
                cls.tables[name] = rendered_table(name)

    @classmethod
    def every_member(cls):
        return {member for tier in TIERS for member in cls.members[tier]}

    def test_the_member_list_is_shaped_and_says_why_each_one_belongs(self):
        problems = []
        for name, (tier, reason) in sorted(EXPECTED_MEMBERS.items()):
            if tier not in TIERS:
                problems.append("%s: it is put in %r, which is not one of the three tiers" % (name, tier))
            if not reason.strip():
                problems.append("%s: this row does not say why it belongs to the session source" % name)
        self.assertEqual(problems, [], "the members of the three session-source tiers: %s" % problems)

    def test_the_reading_is_not_vacuous(self):
        for tier in TIERS:
            self.assertGreaterEqual(len(self.members[tier]), 1,
                                    "not one member of %s was read: the scan has not kept up with the code and this criterion would spin on nothing" % tier)
        self.assertGreaterEqual(len(self.every_member()), 9,
                                "the three tiers together only yield %d members" % len(self.every_member()))
        joined_names = {name for tier in TIERS for name in self.joined[tier]}
        self.assertGreaterEqual(len(joined_names), 6,
                                "only %d entries take the session source in this program: %s"
                                % (len(joined_names), sorted(joined_names)))
        for name in sorted(joined_names):
            self.assertTrue(self.tables[name], "the parameter table of entry %s came out empty" % name)

    def test_every_joined_entry_declares_that_whole_tier(self):
        problems = []
        for tier in TIERS:
            members = self.members[tier]
            for name in self.joined[tier]:
                declared = [param for param in self.by_name[name] if param in set(members)]
                problems += set_problems(members, declared, "what the entry %r declares for %s" % (name, tier))
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_entries_that_have_not_joined_yet_are_the_declared_ones(self):
        problems = ["%s: it declares every session-source tier yet is still on the 'not joined yet' list (cross it off)" % name
                    for name in sorted(NOT_JOINED_YET)
                    if name in self.by_name
                    and all(not set(self.members[tier]) - set(self.by_name[name]) for tier in TIERS)]
        problems += ["%s: it declares something from the session source (%s) yet is not on the 'not joined yet' list: either take the whole tier, "
                     "or write down why it does not count" % (name, sorted(set(self.by_name[name])
                                                            & set(self.every_member())))
                     for name in self.partly if name not in NOT_JOINED_YET]
        problems += ["%s: the list carries it but it now declares not one group member (cross it off)" % name
                     for name in sorted(set(NOT_JOINED_YET) & set(self.by_name))
                     if name not in self.partly]
        problems += ["%s: the reason for not having joined is empty" % name
                     for name in sorted(NOT_JOINED_YET) if not NOT_JOINED_YET[name].strip()]
        self.assertEqual(problems, [], "the 'not joined yet' list: %s" % problems)

    def test_the_tiers_an_entry_does_not_take_are_named_with_a_reason(self):
        touching = sorted(name for name, params in self.by_name.items()
                          if not set(params).isdisjoint(self.every_member()))
        wanted = set()
        for name in touching:
            for tier in TIERS:
                if set(self.by_name[name]).isdisjoint(self.members[tier]):
                    wanted.add((name, tier))
        problems = []
        for pair in sorted(set(NOT_A_TIER) - wanted):
            problems.append("%s / %s: the list says it does not take this tier, yet it either takes it or declares members of the group"
                            % pair)
        for pair in sorted(wanted - set(NOT_A_TIER)):
            problems.append("%s / %s: it declares not one member of this tier yet is not on the 'not joined yet' list - "
                            "either write down why it does not count" % pair)
        problems += ["%s / %s: the reason for not taking this tier is empty" % pair
                     for pair in sorted(NOT_A_TIER) if not NOT_A_TIER[pair].strip()]
        self.assertEqual(problems, [], "the 'takes no tier at all' list: %s" % problems)

    def test_those_rows_are_word_for_word_the_same_everywhere(self):
        for tier in TIERS:
            names = self.joined[tier]
            self.assertGreaterEqual(len(names), 3,
                                    "%s has only %d entries that take it => this one reads nothing" % (tier, len(names)))
            reference = names[0]
            for name in names[1:]:
                with self.subTest(tier=tier, entry=name):
                    problems = drift_problems(self.tables[reference], self.tables[name], reference,
                                              name, self.members[tier])
                    self.assertEqual(problems, [],
                                     "%s: the %s that %s renders is **not word for word identical**: %s"
                                     % (tier, name, self.members[tier], problems))

    def test_a_member_is_word_for_word_wherever_any_entry_declares_it(self):
        declaring = sorted(name for name, params in self.by_name.items()
                           if not set(params).isdisjoint(self.every_member()))
        self.assertGreaterEqual(len(declaring), 7,
                                "only %d entries declare a member of the session source: the verdict would read nothing (%s)"
                                % (len(declaring), declaring))
        tables = {}
        for name in declaring:
            rendered = rendered_table(name)
            wanted = sorted(set(self.by_name[name]) & set(self.every_member()))
            tables[name] = {member: rendered[member] for member in wanted}
        problems = one_sentence_per_member(tables)
        self.assertEqual(problems, [], "one and the same group member is not one and the same sentence across several entries: %s" % problems)

    def test_the_shared_declaration_carries_no_requiredness(self):
        problems = []
        for tier in TIERS:
            for name in self.joined[tier]:
                for member in self.members[tier]:
                    row = self.tables[name].get(member)
                    if row is None:
                        problems.append("%s / %s is not in the rendered table" % (name, member))
                    elif row[1] != "optional":
                        problems.append("%s / %s is marked %s in the shared declaration => requiredness was pushed into this tier"
                                        % (name, member, row[1]))
        self.assertEqual(problems, [], "%s" % problems)


    def test_a_one_word_drift_in_one_family_is_red_and_names_it(self):
        tier = "session_source_params"
        reference = self.joined[tier][0]
        other = self.joined[tier][-1]
        original = self.tables[other]
        victim = sorted(set(self.members[tier]) & set(original))[0]
        token, state, text = original[victim]
        drifted = dict(original)
        drifted[victim] = (token, state, text.replace("the", "a", 1))
        self.assertNotEqual(drifted[victim], original[victim], "this sample shows no change => the counter-evidence spins on nothing")
        problems = drift_problems(self.tables[reference], drifted, reference, other, (victim,))
        self.assertTrue(problems, "after swapping one word the verbatim criterion is still green => it spins on nothing")
        self.assertIn(other, problems[0])
        self.assertIn(victim, problems[0])
        self.assertIn("from character %d" % first_difference(self.tables[reference][victim],
                                                    drifted[victim]), problems[0])

    def test_dropping_one_member_from_one_family_is_red_and_names_it(self):
        tier = "session_range_params"
        other = self.joined[tier][-1]
        table = self.tables[other]
        victim = sorted(set(self.members[tier]) & set(table))[0]
        trimmed = dict(table)
        del trimmed[victim]
        problems = set_problems(self.members[tier], [p for p in trimmed if p in set(self.members[tier])],
                                "what the entry %r declares for %s (after dropping %r)" % (other, tier, victim))
        self.assertTrue(problems, "after dropping %r the bidirectional check is still green => it spins on nothing" % victim)
        self.assertIn(victim, " ".join(problems))

    def test_one_word_drift_in_a_partly_joined_family_is_red_and_names_it(self):
        singles = [name for name in sorted(NOT_JOINED_YET)
                   if len(set(self.by_name[name]) & self.every_member()) == 1]
        self.assertTrue(singles,
                        "not one family on the 'not joined yet' list declares exactly one group member: this"
                        " counter-evidence has nowhere to land (the families there: %s)"
                        % sorted((name, sorted(set(self.by_name[name]) & self.every_member()))
                                 for name in NOT_JOINED_YET if name in self.by_name))
        victim_entry = singles[0]
        self.assertIn(victim_entry, self.by_name, "the counter-evidence has to land on a family that really takes exactly one item")
        members = sorted(set(self.by_name[victim_entry]) & set(self.every_member()))
        self.assertEqual(len(members), 1,
                         "the premise of the counter-evidence is that this family declares exactly one group member: %s" % members)
        victim = members[0]
        row = rendered_table(victim_entry)[victim]
        position = min(5, len(row[2]) - 1)
        replacement = "x" if row[2][position] != "x" else "y"
        drifted = (row[0], row[1], row[2][:position] + replacement + row[2][position + 1:])
        self.assertNotEqual(drifted, row, "this sample shows no change => the counter-evidence spins on nothing")
        reference = sorted(name for name in self.by_name
                           if name != victim_entry and victim in self.by_name[name])[0]
        tables = {reference: {victim: rendered_table(reference)[victim]},
                  victim_entry: {victim: drifted}}
        problems = one_sentence_per_member(tables)
        self.assertTrue(problems,
                        "after rewording a family that takes exactly one item the verdict is still green => it spins on nothing")
        self.assertIn(victim_entry, problems[0])
        self.assertIn(victim, problems[0])
        self.assertIn("from character %d" % first_difference(rendered_table(reference)[victim],
                                                    drifted), problems[0])

    def test_a_family_declaring_a_parameter_it_does_not_accept_is_red_and_names_it(self):
        os.makedirs(TMP, exist_ok=True)
        entry, tier = sorted(NOT_A_TIER)[-1]
        members = self.members[tier]
        self.assertNotIn(entry, self.joined[tier], "the counter-evidence has to land on a family that takes nothing")
        verdicts = {}
        for member in members:
            proc = run_gui(entry, *argv_for(member, takes_value(entry, member)))
            blob = (proc.stdout or "") + (proc.stderr or "")
            self.assertEqual(proc.returncode, 2,
                             "%s accepted %r which it does not declare (rc=%d): %s"
                             % (entry, member, proc.returncode, blob))
            self.assertIn("--" + member, blob, "the refusal must name that parameter: %s" % blob)
            verdicts[member] = proc.returncode

        def acceptance_problems(declared):
            problems = []
            for member in members:
                claims = member in declared
                accepts = verdicts[member] != 2
                if claims != accepts:
                    problems.append("%s / %s: %s, but running the binary for real gives %s (the two readings disagree)"
                                    % (entry, member,
                                       "the declaration accepts it" if claims else "the declaration does not name it",
                                       "accepts it" if accepts else "refuses it by name"))
            return problems

        self.assertEqual(acceptance_problems(declared_of(entry)), [],
                         "positive control: this family currently declares no rejected argument")
        smuggled = set(declared_of(entry)) | {members[0]}
        problems = acceptance_problems(smuggled)
        self.assertTrue(problems, "after making that family declare one more rejected argument the verdict is still green => it spins on nothing")
        self.assertIn(members[0], problems[0])


class TheRequirednessIsAPerEntryFactTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.declared = all_entry_params()
        cls.declares_model = {name: params for name, params in cls.declared.items()
                              if "model" in params}

    def test_every_entry_that_declares_the_model_has_a_written_verdict(self):
        wanted = sorted(self.declares_model)
        problems = ["%s: it declares the session-source --model but does not say what verdict this entry gives when it is left out"
                    % name for name in wanted if name not in NO_MODEL_VERDICT]
        problems += ["%s: the list carries it but it no longer declares --model (cross it off)" % name
                     for name in sorted(NO_MODEL_VERDICT) if name not in self.declares_model]
        problems += ["%s: either the verdict or the reason for the no---model case is empty" % name
                     for name in sorted(NO_MODEL_VERDICT)
                     if len(NO_MODEL_VERDICT[name]) != 2 or not NO_MODEL_VERDICT[name][1].strip()]
        self.assertEqual(problems, [], "the 'requiredness is a per-entry fact' list: %s" % problems)

    def test_a_missing_model_is_judged_by_the_entry_that_declares_it(self):
        products = {
            "viewport_render": os.path.join(TMP, "no-model.png"),
        }
        for path in products.values():
            rm(path)
        extra = {
            "viewport_render": ["--shot", products["viewport_render"]],
            "gizmo_probe": ["--op", "select:1"],
            "gizmo_window": ["--op", "select:1"],
            "timeline_probe": ["--scrub", "0"],
            "python": ["--script", os.path.join(ROOT, "tests", "blender", "empty_session_probe.py")],
        }
        for name in sorted(extra):
            verdict, reason = NO_MODEL_VERDICT[name]
            if verdict == "window":
                continue
            with self.subTest(entry=name):
                self.assertIn("model", rendered_table(name)["model"][0],
                              "this family no longer declares --model (this table should drop it)")
                proc = run_gui(name, *extra[name])
                blob = (proc.stdout or "") + (proc.stderr or "")
                if verdict == "runs":
                    self.assertEqual(proc.returncode, 0,
                                     "%s takes --model as optional, yet it cannot finish without it (reason: %s): %s"
                                     % (name, reason, text_of(proc)))
                    continue
                self.assertIn("--model", blob, "the verdict must name which parameter is missing: %s" % text_of(proc))
                self.assertEqual(proc.returncode, 2 if verdict == "refused" else 1,
                                 "the exit code of %s without --model is not the %s band (reason: %s): %s"
                                 % (name, verdict, reason, text_of(proc)))
                if verdict == "refused":
                    self.assertEqual(proc.stdout, "",
                                     "a refusal means nothing was done: stdout must not carry half a screen of output%s" % proc.stdout)
                    self.assertFalse(os.path.exists(products[name]),
                                     "the refused run left a product behind: %s" % products.get(name))
        model = os.path.join(ROOT, "assets", "fixtures", "single-leg-ik.pmx")
        for name in sorted(name for name, (verdict, _why) in NO_MODEL_VERDICT.items() if verdict == "refused"):
            with self.subTest(entry=name):
                argv = [name, "--model", model] + extra[name]
                rm(products[name])
                proc = run_gui(*argv)
                self.assertNotEqual(proc.returncode, 2,
                                    "%s refuses even when --model is given => that verdict holds for anything: %s"
                                    % (name, text_of(proc)))


class TheEntriesRefuseWhatTheyDoNotDeclareTest(unittest.TestCase):

    def test_a_parameter_of_another_entry_is_refused_with_its_name(self):
        product = os.path.join(TMP, "refused.json")
        png = os.path.join(TMP, "refused.png")
        for path in (product, png):
            rm(path)
        proc = run_cli("timeline_dump", "--output", product, "--shot", png)
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 2, "the data-path entry accepted --shot, which belongs only to the real-window entry: %s" % blob)
        self.assertIn("--shot", blob, "the refusal must name that parameter: %s" % blob)
        self.assertIn("timeline_dump", blob, "the refusal must name which entry it is: %s" % blob)
        self.assertEqual(proc.stdout, "", "a refusal means nothing was done: stdout must not carry half a screen of output\n%s" % proc.stdout)
        self.assertFalse(os.path.exists(product), "the refused run left a JSON behind: %s" % product)
        self.assertFalse(os.path.exists(png), "the refused run left a screenshot behind: %s" % png)

    def test_the_output_group_is_only_where_it_writes(self):
        for name in ("timeline_window", "timeline_probe"):
            for parameter in ("project-save", "project-write-motion", "project-write-graph"):
                with self.subTest(entry=name, parameter=parameter):
                    proc = run_gui(name, "--" + parameter, os.path.join(TMP, "out.bin"))
                    blob = (proc.stdout or "") + (proc.stderr or "")
                    self.assertEqual(proc.returncode, 2,
                                     "%r accepted %r (it has no use on that entry): %s"
                                     % (name, parameter, blob))
                    self.assertIn(parameter, blob, blob)

    def test_project_load_stays_exclusive_with_the_other_session_source_parameters(self):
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
                proc = run_cli(*argv)
                blob = (proc.stdout or "") + (proc.stderr or "")
                self.assertEqual(proc.returncode, 2,
                                 "%s given together with --project-load is not rc=2 after all: %s" % (parameter, blob))
                self.assertIn("--" + parameter, blob, "the refusal must name the one it collided with: %s" % blob)
                self.assertEqual(proc.stdout, "", blob)
                self.assertFalse(os.path.exists(os.path.join(TMP, "conflict.json")),
                                 "the refused run left a product behind: %s" % blob)

    def test_the_old_flag_spellings_are_gone(self):
        for old in ("--timeline-dump", "--timeline-window", "--timeline-probe", "--timeline-scrub",
                    "--timeline-play", "--timeline-shot", "--no-frame-cache", "--project-save",
                    "--project-write-motion", "--project-write-graph", "--camera-aspect"):
            with self.subTest(flag=old):
                proc = run_gui(old, "1")
                blob = (proc.stdout or "") + (proc.stderr or "")
                self.assertEqual(proc.returncode, 2, "%s is still accepted after all (the old spellings were removed completely): %s"
                                 % (old, blob))
                self.assertIn(old, blob, "the refusal must name it: %s" % blob)

    def test_the_timeline_entries_are_registered_and_the_reading_is_only_an_operator(self):
        # 要用本模块自己的启动器，直接 subprocess.run 会让判据取决于机器上有没有 Qt
        listed = run_gui("--help")
        self.assertEqual(listed.returncode, 0,
                         "mmdm_gui --help cannot even run itself (%s): %s"
                         % (os.path.basename(gui_environment().exe), text_of(listed)))
        for name in ("timeline_window", "timeline_probe"):
            help_text = run_gui("--help", name)
            self.assertEqual(help_text.returncode, 0,
                             "%s is a first-class entry, yet --help cannot produce its table: %s"
                             % (name, help_text.stderr))
        entry_listing_text(listed)
        listing = text_of(listed)
        for internal in ("timeline_probe",):
            self.assertNotIn(internal, listing,
                             "an internal entry shows up in the listing (its whole meaning is to stay out of the listing): %s" % listing)
        self.assertIn("timeline_window", listing, "the real window entry is one a user opens by hand, so it has to be in the listing")
        gone = run_gui("--help", "timeline_dump")
        self.assertNotEqual(gone.returncode, 0,
                            "the reading is still a table of this program's entries after all: %s"
                            % text_of(gone))
        self.assertNotIn("timeline_dump", listing,
                         "a name this program has no entry for appears in its listing: %s" % listing)
        named = run_cli("--help", "timeline_dump")
        self.assertEqual(named.returncode, 0,
                         "the command line cannot name that reading any more (it is an operator there): %s"
                         % text_of(named))
        self.assertIn("--output", operator_page_text(named, "timeline_dump"),
                      "the operator's own parameter table does not render: %s" % text_of(named))


#  这一份读的是 src/gui/entries.cpp 的入口表：本模块自己的判据一条也不调用它，它留在这里是因为
#  test_141_the_sources_say_it 的那条「每个声明过的参数要么来自一个组、要么是入口自己写的那一行」
#  用它。判据不读源码这条口径要落到这里，得先让那一族搬走（票 07 只搬了自己那几族，所以留着）。
ENTRY_ROW_INLINE = re.compile(r'^\s*\{"(?P<name>[a-z][a-z0-9_]*)",\s*EntryVisibility::(?P<visibility>Visible|Internal),')
ENTRY_TABLE = os.path.join(ROOT, "src", "gui", "entries.cpp")
PARAM_ROW = re.compile(r'^\s*\{"(?P<name>[a-z][a-z0-9_-]*)",\s*(?P<required>true|false),\s*(?P<takes_value>true|false),')


def inline_entry_params():
    with open(ENTRY_TABLE, encoding="utf-8") as handle:
        lines = handle.read().split("\n")
    out = {}
    entry = None
    for line in lines:
        row = ENTRY_ROW_INLINE.match(line)
        if row is not None:
            entry = row.group("name")
            out.setdefault(entry, [])
            continue
        if entry is None:
            continue
        param = PARAM_ROW.match(line)
        if param is not None:
            out[entry].append(param.group("name"))
    return out


class TheReadingsDeclareTheSameTiersTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.members = {tier: members_of(tier) for tier in TIERS}
        cls.tables = {}
        for name in READINGS:
            proc = run_cli("--help", name)
            assert proc.returncode == 0, "cannot render the --help of the reading %s: %s" % (name, text_of(proc))
            cls.tables[name] = rendered_param_lines(operator_page_text(proc, name))
        cls.declared = {name: set(cls.tables[name]) for name in READINGS}

    def holds_of(self, declared, name, tier):
        return sorted(member for member in self.members[tier] if member in declared[name])

    def tier_problems(self, declared):
        problems = []
        for name in READINGS:
            for tier in TIERS:
                holds = self.holds_of(declared, name, tier)
                whole = len(holds) == len(self.members[tier])
                note = READING_PARTLY.get((name, tier)) or READING_NOT_A_TIER.get((name, tier))
                if tier in READING_JOINED[name]:
                    problems += set_problems(self.members[tier], holds,
                                             "what the reading %r declares for %s" % (name, tier))
                    if (name, tier) in READING_PARTLY or (name, tier) in READING_NOT_A_TIER:
                        problems.append("%s / %s: the list says this tier is not taken, yet the reading is on the"
                                        " joining list" % (name, tier))
                    continue
                if whole:
                    problems.append("%s / %s: it declares the whole tier yet is not on the joining list (cross it off)"
                                    % (name, tier))
                    continue
                if not holds and (name, tier) not in READING_NOT_A_TIER:
                    problems.append("%s / %s: it declares not one member of this tier yet no reason says why"
                                    % (name, tier))
                if holds and not whole and (name, tier) not in READING_PARTLY:
                    problems.append("%s / %s: it declares %s of this tier, so it is half a copy with no reason"
                                    " written (%s)" % (name, tier, holds, sorted(set(self.members[tier]) - set(holds))))
                if holds and whole and note is not None:
                    problems.append("%s / %s: the note says it does not take this tier, yet it declares all of it"
                                    % (name, tier))
        for pair, reason in sorted(list(READING_PARTLY.items()) + list(READING_NOT_A_TIER.items())):
            if pair[0] not in READINGS:
                problems.append("%s / %s: the list carries a name that is not one of the readings any more" % pair)
            if not reason.strip():
                problems.append("%s / %s: the reason is empty" % pair)
        return problems

    def test_every_reading_takes_a_whole_tier_or_says_why_not(self):
        problems = self.tier_problems(self.declared)
        self.assertEqual(problems, [], "which tier each reading takes: %s" % problems)

    def test_the_reading_is_not_vacuous(self):
        self.assertGreaterEqual(len(READINGS), 3, "fewer than three readings were read: the scan fell behind")
        for name in READINGS:
            self.assertTrue(self.tables[name], "the parameter table of the reading %r came out empty" % name)
        joined = {tier for name in READINGS for tier in READING_JOINED[name]}
        self.assertEqual(sorted(joined), sorted(TIERS),
                         "the three readings between them no longer take every tier (the table would read nothing): %s"
                         % sorted(joined))
        self.assertTrue(any(not self.holds_of(self.declared, name, tier)
                            for name in READINGS for tier in TIERS),
                        "every reading takes every tier: the 'not a tier' rows would judge nothing")

    def test_dropping_one_member_from_a_reading_is_red_and_names_it(self):
        name = "timeline_dump"
        tier = "session_range_params"
        victim = sorted(self.members[tier])[0]
        trimmed = {other: (set(params) - {victim} if other == name else params)
                   for other, params in self.declared.items()}
        problems = self.tier_problems(trimmed)
        self.assertTrue(problems, "after dropping %r from %r this verdict is still green => it is vacuous"
                        % (victim, name))
        self.assertIn(victim, " ".join(problems))

    def test_a_reading_declaring_a_member_it_does_not_take_is_red_and_names_it(self):
        victim = sorted(self.members["session_range_params"])[0]
        smuggled = {other: (set(params) | {victim} if other == "viewport_dump" else params)
                    for other, params in self.declared.items()}
        problems = self.tier_problems(smuggled)
        self.assertTrue(problems, "after making viewport_dump declare %r the verdict is still green => it spins on nothing" % victim)
        self.assertIn(victim, " ".join(problems))
        self.assertIn("viewport_dump", " ".join(problems))

    def test_a_reading_without_a_model_gives_its_own_verdict(self):
        os.makedirs(TMP, exist_ok=True)
        model = os.path.join(ROOT, "assets", "fixtures", "single-leg-ik.pmx")
        for name in READINGS:
            with self.subTest(reading=name):
                verdict, reason = READING_NO_MODEL_VERDICT[name]
                product = os.path.join(TMP, "no-model-%s.json" % name)
                rm(product)
                proc = run_cli(name, "--output", product, *READING_TAIL[name])
                blob = text_of(proc)
                self.assertIn("--model", blob, "the verdict must name which parameter is missing: %s" % blob)
                self.assertEqual(proc.returncode, 2 if verdict == "refused" else 1,
                                 "the exit code of %s without --model is not the %s band (reason: %s): %s"
                                 % (name, verdict, reason, blob))
                if verdict == "refused":
                    self.assertEqual(proc.stdout, "",
                                     "a refusal means nothing was done: stdout must not carry half a screen%s"
                                     % proc.stdout)
                    self.assertFalse(os.path.exists(product), "the refused run left a product behind: %s" % product)
                    rm(product)
                    given = run_cli(name, "--model", model, "--output", product, *READING_TAIL[name])
                    self.assertNotEqual(given.returncode, 2,
                                        "%s refuses even when --model is given => that verdict holds for anything: %s"
                                        % (name, text_of(given)))

    def test_the_no_model_table_is_the_readings_one(self):
        problems = ["%s: this reading has no written verdict for the no---model case" % name
                    for name in READINGS if name not in READING_NO_MODEL_VERDICT]
        problems += ["%s: the table carries it but it is not one of the readings (cross it off)" % name
                     for name in READING_NO_MODEL_VERDICT if name not in READINGS]
        problems += ["%s: either the verdict or the reason is empty" % name
                     for name in READING_NO_MODEL_VERDICT
                     if len(READING_NO_MODEL_VERDICT[name]) != 2 or not READING_NO_MODEL_VERDICT[name][1].strip()]
        self.assertEqual(problems, [], "the reading's own no---model verdicts: %s" % problems)


if __name__ == "__main__":
    unittest.main(verbosity=2)
