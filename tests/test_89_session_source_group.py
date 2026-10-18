#!/usr/bin/env python3
"""会话来源那几个名字在**每一个声明它们的入口**里都是同一份声明：一个名字一个含义。

判的是**行为与集合**，不判措辞：

* 会话来源**分三层**（src/gui/param_groups.cpp），分层的依据只有一条：**哪一族真的实现了它**。
  成员从那份声明里读，不是本文件里的名录；本文件只把每一层与「票面点名的那九样」逐条对上。
* 每一层的成员，声明了它的入口必须**整层**声明（双向，逐条点名）：半份就是"这一族自己抄了
  了一份"，那正是这一组要拆掉的东西。
* 这些入口渲染出来的那几行（写法 / required / 帮助句）**逐字相同** —— 同一份声明拼出来的表
  本来就该逐字相同；手抄一份就会立刻漂，而这正是这条判据抓的坏法。红的时候点名是哪一族、哪个
  名字、**从第几个字符起**漂了。
* 「必填」是**每个入口自己的事实**：共享声明里没有它，缺模型的入口在**取值期**自己点名拒绝或
  判定否（NO_MODEL_VERDICT 逐条写清是这一档、为什么）。把它做成共享声明里一个所有族共用的
  bool，会把"视口没有模型就装不出场景"这句话对所有族都讲一遍，而它对别的族不成立。
* 每一条守护都配一条反证：把某一族那句话改一个词 / 从一张表里摘掉一个成员 / 让某一族多声明
  一个它不接受的参数，同一个判定必须红并点名它。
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

from test_59_window_wiring import gui_environment, run_raw as run_gui, text_of  # noqa: E402
from test_14_viewport import run_cli  # noqa: E402   —— 那三条读数住在命令行那个程序（不链 Qt，不占窗口冷启）
from test_87_gui_entries import (  # noqa: E402
    GROUP_CALL, GROUP_DECLARATION, PARAM_DECL_ROW, block_after, read_declaration, read_group)
#   读一页帮助**先问它成形了没有**（唯一实现住在 tests/api_json_support.py）：短了一截的读数在那一步
#   具名抛出，于是本模块读到的「少了一行」只可能是产品。
from api_json_support import entry_listing_text, entry_page_text, operator_page_text  # noqa: E402

import tmp_root

PARAMS_HEADING = "params:"
TMP = tmp_root.tmp_dir("t89-session-source-group")

#   会话来源那三层。每一层回答"哪一族真的实现了这一层"，所以它不是按名字分的组。
TIERS = ("session_source_params", "session_range_params", "session_load_params")

#   票面点名的会话来源那九样（起止帧算两项，帧缓存是那个开关）：逐条写清它落在**哪一层**、
#   以及它为什么在会话来源里 —— 这不是第二份参数表，而是"这一层到底管什么"的对照。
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

#   **接了某一层**的入口：那一层的成员整个拼进它的参数表，于是渲染出来的那几行与别的入口逐字
#   相同。视口与手柄两族也在里面 —— 它们接的是自己真的实现了的那几层，而不是整份（接了不实现的
#   那几项就等于在帮助里声明一个入口不接受的参数，那正是票 09 刚拆掉的病）。
#   半层（只接某一层里的一项）不算接了这一层：它与「一层都不接」是两种缺口，分住下面那两张表
#   —— 票 03 之后手柄那三族就落在这一档上（第 3 层里它们实现了 --preview，另外三项没有实现）。
JOINED = {
    "session_source_params": ("python", "timeline_window", "timeline_probe",
                              "viewport_render", "gizmo_probe", "gizmo_window"),
    "session_range_params": ("python", "timeline_window", "timeline_probe",
                             "gizmo_probe", "gizmo_window"),
    "session_load_params": ("python", "timeline_window", "timeline_probe"),
}

#   **声明了某一层里的一部分**的入口（半份 = 自己抄了一份）：逐个写清它为什么接不了整层。
#   「一项都不声明、整层不接」的族在下面那张 NOT_A_TIER 里 —— 那是另一种缺口（没实现）。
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

#   **一层都不接**的族 × 层：逐条写清它为什么不接。票 07 报的两个阻塞项就落在这张表上
#   （camera-aspect 那一行是第一个；project-load / no-frame-cache 那一行是第二个）。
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

#   「不给 --model 时这一条入口给什么结论」：**每个入口自己的事实**，逐条写清是这一档、为什么。
#   判的是行为：真的跑一次二进制读它的退出码、那一行有没有点名 --model、以及磁盘上有没有东西。
#   refused   = 什么都没做（rc=2，点名 --model，stdout 空，没有产物）
#   judged_no = 跑了、判定否（rc=1，点名 --model）—— 这一族把「为什么红」写进那份 JSON，它就是字据
#   runs      = 模型对它可选：这一条不报告那些摘要，没有模型照样跑完
#   window    = 这一条打开真窗口等人，不在本判据里真跑（理由逐条写在那一格里）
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

#   那三条读数**离开了这个程序**：它们是命令行那个程序的内部算子（timeline_dump / viewport_dump /
#   gizmo_dump）。它们各自拼了哪几层会话来源，读的是**算子侧的参数表**（真跑 `mmdm --help <算子>`
#   得到的），判的性质与入口那一侧逐条相同：整层就整层、半层要写清为什么、一层都不接也要写清为什么。
#   名字 / 必填 / 吃不吃值逐字沿用入口那一份声明，所以这一族说的是同一件事，只是换了一个宿主。
READINGS = ("timeline_dump", "viewport_dump", "gizmo_dump")
READING_JOINED = {
    "timeline_dump": ("session_source_params", "session_range_params", "session_load_params"),
    "viewport_dump": ("session_source_params",),
    "gizmo_dump": ("session_source_params", "session_range_params"),
}
#   只接了某一层里一部分的那几条（半层 = 自己抄了一份，要写清为什么接不了整层）。
READING_PARTLY = {
    ("gizmo_dump", "session_load_params"):
        "它收下了这一层里的 --preview（世界从哪开始：这条读数自己开一个会话，那一档真的流到世界里"
        "去了），另外三项（工程装载 / 帧缓存 / 相机宽高比）它没有实现 —— 它的宽高比就是 --viewport-size"
        " 那一对像素 ⇒ 接不了整层。豁免的是「整层」，不是那一行。",
}
#   一层都不接的那几格：逐条写清为什么。
READING_NOT_A_TIER = {
    ("viewport_dump", "session_range_params"):
        "这条读数只看一帧（--start 到 --frame）：没有末帧，也不读 profile / 子步 / 约束图。接进来就得"
        "声明四个它不接受的参数，帮助会骗人。",
    ("viewport_dump", "session_load_params"):
        "它**只装配一帧**：连会话都不开（没有 TimelineSession、也没有要建的世界），所以「世界从哪开始」"
        "在它那里无处可用 —— 声明它就是声明一个自己用不到的参数（本仓明令禁止）。同一层的工程装载与"
        "帧缓存也没有实现；它的画面宽高比就是 --viewport-size 那一对像素。",
}
#   「不给 --model 时这条读数给什么结论」：同样是每条读数自己的事实（与上面那张入口表分开住，
#   因为宿主不同）。refused = rc=2、点名 --model、stdout 空、不留产物；judged_no = 跑了、判否（rc=1）。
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
#   让一条读数在没有 --model 时真的走到它自己那句结论上（产物路径由调用方给）。
READING_TAIL = {
    "viewport_dump": (),
    "timeline_dump": ("--scrub", "0"),
    "gizmo_dump": ("--op", "select:1"),
}

ROW = re.compile(r"^ {2}(?P<token>--[a-z][a-z0-9-]* <value>|--[a-z][a-z0-9-]* \(flag\))"
                  r" +(?P<state>required|optional)(?: {2}(?P<help>.*))?$")

ENTRY_ROW = re.compile(r'^\s*\{"(?P<name>[a-z][a-z0-9_]*)",\s*EntryVisibility::(?P<visibility>Visible|Internal),')
DECLARATION = os.path.join(ROOT, "src", "gui", "entries.cpp")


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
            raise AssertionError("a row of the parameter table is not 'name ...': %r" % line)
        out[match.group("token").split()[0][2:]] = (match.group("token"), match.group("state"),
                                                    match.group("help") or "")
    return out


def first_difference(left, right):
    """两个句子第一个不一样的字符在第几个（从 1 数）。"""
    for index, pair in enumerate(zip(left, right)):
        if pair[0] != pair[1]:
            return index + 1
    return min(len(left), len(right)) + 1


def drift_problems(reference, other, reference_name, other_name, members):
    """两张表里那一层逐字比：不一致就点名是哪一族、哪个名字、从第几个字符起漂了。"""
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


def splices_by_entry(path=DECLARATION):
    """{入口名: 它拼了哪几层参数组} —— 读的是那张声明表本身，不是本文件里的名录。"""
    with open(path, encoding="utf-8") as handle:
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
        for call in GROUP_CALL.finditer(line):
            if call.group("group") not in out[entry]:
                out[entry].append(call.group("group"))
    return out


RENDERED = {}


def declared_params_of(entry):
    """声明表里那个入口的那一份参数名（成形检查的刻度：声明了参数而这一页一行都没有）。"""
    for name, _visibility, params in read_declaration():
        if name == entry:
            return params
    return []


def rendered_table(name):
    if name not in RENDERED:
        proc = run_gui("--help", name)
        assert proc.returncode == 0, "cannot render the --help of %s: %s" % (name, proc.stderr)
        RENDERED[name] = rendered_param_lines(entry_page_text(proc, name, declared_params_of(name)))
    return RENDERED[name]


NL = chr(10)


#   「同一个组内参数，在**每一个**声明它的入口里逐字相同」：不一致就点名哪一族、哪个名字、
#   第几个字符起漂。tables = {入口: {参数名: (写法, 状态, 帮助句)}}。
#
#   这条判定**不豁免那句话**：只接了某一层里一项的族（窗口探针的 --profile）也在射程里；
#   能豁免的是「整层」，豁免要写理由（NOT_JOINED_YET / NOT_A_TIER）。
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
    return read_group(tier)


def declared_of(name, declared=None):
    for entry, _visibility, params in (declared if declared is not None else read_declaration()):
        if entry == name:
            return params
    return []


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


#   那一项吃不吃值：读那份共享声明，不看某个入口渲染出来的表 —— 那个入口本来就没声明它。
def takes_value(tier, member):
    with open(GROUP_DECLARATION, encoding="utf-8") as handle:
        body = handle.read().split(NL)
    inside = False
    for line in body:
        if line.startswith("const std::vector<EntryParam>& %s(" % tier):
            inside = True
            continue
        if not inside:
            continue
        if line.strip() == "};":
            break
        row = PARAM_DECL_ROW.match(line)
        if row is not None and row.group("name") == member:
            return row.group("takes_value") == "true"
    raise AssertionError("%s does not hold %s" % (tier, member))


#   给一个参数拼一条它被收下了吗的命令行（开关型的不给值）。
def argv_for(member, eats_value):
    return ["--" + member, "1"] if eats_value else ["--" + member]


class TheSessionSourceIsOneDeclarationTest(unittest.TestCase):
    #   每一层在每一个**接了它的入口**里都是同一份：集合双向 + 渲染逐字相同（红的时候点名到字符）。

    @classmethod
    def setUpClass(cls):
        cls.members = {tier: members_of(tier) for tier in TIERS}
        cls.splices = splices_by_entry()
        cls.entries = read_declaration()
        cls.by_name = {name: params for name, _visibility, params in cls.entries}
        cls.joined = {tier: [name for name in JOINED[tier] if name in cls.by_name] for tier in TIERS}
        #   "半份"= 声明了某一层里的成员，可那一层它**没有整层接上**：那才是自己抄了一份。
        cls.partly = sorted(name for name, params in cls.by_name.items()
                            if any(tier not in cls.splices.get(name, [])
                                   and not set(params).isdisjoint(set(cls.members[tier]))
                                   for tier in TIERS))
        cls.tables = {}
        for tier in TIERS:
            for name in cls.joined[tier]:
                if name in cls.tables:
                    continue
                proc = run_gui("--help", name)
                assert proc.returncode == 0, "cannot render the --help of %s: %s" % (name, proc.stderr)
                cls.tables[name] = rendered_param_lines(proc.stdout)

    @classmethod
    def every_member(cls):
        return {member for tier in TIERS for member in cls.members[tier]}

    def test_the_nine_names_live_in_the_declared_tiers(self):
        declared = {member: tier for tier in TIERS for member in self.members[tier]}
        problems = []
        for name in sorted(set(EXPECTED_MEMBERS) - set(declared)):
            problems.append("%s: the expected member list names it as one of the session-source tiers but the three-tier declaration does not hold it" % name)
        for name in sorted(set(declared) - set(EXPECTED_MEMBERS)):
            problems.append("%s: %s holds it but the expected member list does not name it (either add it there with a reason, or drop it from that tier)"
                            % (name, [tier for tier in TIERS if name in self.members[tier]][0]))
        for name, (tier, reason) in sorted(EXPECTED_MEMBERS.items()):
            if declared.get(name) != tier:
                problems.append("%s: the expected member list puts it in %s, the declaration puts it in %r"
                                % (name, tier, declared.get(name)))
            if not reason.strip():
                problems.append("%s: this row does not say why it belongs to the session source" % name)
        self.assertEqual(problems, [], "the members of the three session-source tiers: %s" % problems)

    def test_the_reading_is_not_vacuous(self):
        for tier in TIERS:
            self.assertGreaterEqual(len(self.members[tier]), 1,
                                    "not one member of %s was read: the scan has not kept up with the code and this criterion would spin on nothing" % tier)
        self.assertGreaterEqual(len(self.every_member()), 9,
                                "the three tiers together only yield %d members" % len(self.every_member()))
        #   第 1 层是**三族都实现**的那一层：这个程序里剩下的入口加上那三条读数（算子面）一共 9 个
        #   宿主，本程序里少于 6 个入口就说明这一条读空了（那三条读数由下面那一族单判）。
        joined_names = {name for tier in TIERS for name in self.joined[tier]}
        self.assertGreaterEqual(len(joined_names), 6,
                                "only %d entries take the session source in this program: %s"
                                % (len(joined_names), sorted(joined_names)))
        for name in sorted(joined_names):
            self.assertTrue(self.tables[name], "the parameter table of entry %s came out empty" % name)

    def test_every_tier_is_spliced_by_exactly_the_entries_the_table_says(self):
        problems = []
        for tier in TIERS:
            got = sorted(name for name, groups in self.splices.items() if tier in groups)
            problems += set_problems(JOINED[tier], got, "the entries joined for %s" % tier)
        self.assertEqual(problems, [], "which family takes which tier: %s" % problems)

    def test_every_joined_entry_declares_that_whole_tier(self):
        problems = []
        for tier in TIERS:
            members = self.members[tier]
            for name in self.joined[tier]:
                declared = [param for param in self.by_name[name] if param in set(members)]
                problems += set_problems(members, declared, "what the entry %r declares for %s" % (name, tier))
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_entries_that_have_not_joined_yet_are_the_declared_ones(self):
        #   「声明了某一层里的一部分」：接了整层的入口不在这一格里（它归上面那条判据管），一个组内
        #   参数都不声明的也不在（那是 NOT_A_TIER，那是另一种缺口）。
        problems = ["%s: it takes every session-source tier yet is still on the 'not joined yet' list (cross it off)" % name
                    for name in sorted(NOT_JOINED_YET)
                    if name in self.by_name
                    and all(tier in self.splices.get(name, []) for tier in TIERS)]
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

    def test_the_tiers_nobody_spliced_are_named_with_a_reason(self):
        #   「一层都不接」也是契约的一部分：多一族、少一族、或者某族悄悄接了却没从这张表里划掉，都红。
        #   只看**与会话来源打交道**的入口（version / screenshot 那一族与这一组无关，不在表里）。
        touching = sorted(name for name, params in self.by_name.items()
                          if not set(params).isdisjoint(self.every_member()))
        wanted = set()
        for name in touching:
            for tier in TIERS:
                if tier in self.splices.get(name, []):
                    continue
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
        #   本族那条正面读数：**任何一个**声明了组内成员的入口（含只接了一项的那一族），都必须把
        #   那一项渲染成同一行 —— 写法、状态、帮助句三个字段逐字相同。豁免的是「整层」，不是那句话。
        declaring = sorted(name for name, params in self.by_name.items()
                           if not set(params).isdisjoint(self.every_member()))
        #   这里只有入口：那三条读数离开了这个程序（它们是算子），它们自己那几句说明是各面自己的话，
        #   不进这一条（它们的名字与必填由下面那一族在算子面判）。
        self.assertGreaterEqual(len(declaring), 7,
                                "only %d entries declare a member of the session source: the verdict would read nothing (%s)"
                                % (len(declaring), declaring))
        tables = {}
        for name in declaring:
            rendered = rendered_table(name)
            wanted = sorted(set(self.by_name[name]) & set(self.every_member()))
            missing = [member for member in wanted if member not in rendered]
            self.assertEqual(missing, [],
                             "entry %r declares %s but the help does not have it" % (name, missing))
            tables[name] = {member: rendered[member] for member in wanted}
        problems = one_sentence_per_member(tables)
        self.assertEqual(problems, [], "one and the same group member is not one and the same sentence across several entries: %s" % problems)

    def test_the_shared_declaration_carries_no_requiredness(self):
        #   那一列写着 optional 是**声明的事实**：必填不是这一层的事，它是每个入口自己的事实
        #   （不给模型时每个入口给什么结论由下面那条判据真跑一次二进制读）。所以共享声明里出现
        #   required 的话，那一列就会在不同入口里长得不一样 —— 那正是"一个名字一个含义"被拆开。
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

    # ---- 反证：两条坏法都必须让上面那几条红，并在红里点名 ----

    def test_a_one_word_drift_in_one_family_is_red_and_names_it(self):
        #   反证一：模拟某一族自己抄了那份句子（把它的渲染结果改一个词），逐字那条必须点名那个族、
        #   那个名字、从第几个字符起。改的是**被比的那份数据**，不是产品 —— 判据的分辨力因此不依赖
        #   产品恰好有 bug。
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
        #   反证二：模拟某一族只抄了半份（从它的渲染结果里摘掉一个成员），集合双向那条必须点名它。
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
        #   反证：只接了某一层里**一项**的那一族（窗口探针的 --profile）把那句话改一个词 ——
        #   也就是「自己抄了一份」的最小形状 —— 上面那条必须点名窗口探针、--profile、
        #   第几个字符起漂。
        #   票 03 之后这张名单不止一条（手柄那三族也进来了，它们各自声明四项），所以这里**不取排第一
        #   的那一个**：本条反证的落脚点是"只接了一项"的那一族，按那个性质挑（判据自己的期望值）。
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
        #   改**一个字**：取那句话的第 6 个字符换掉它（不挑某个具体的词，所以产品换了措辞之后
        #   这条反证照样成立 —— 它判的是"漂了会不会被看见"，不是"哪一句会被换掉"）。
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
        #   反证三：**真的跑一次二进制**，读"这一族到底收不收这个参数"；然后假装某一族多声明了
        #   一个（票 07 记的那个病：接进来就得声明一个入口不接受的参数），同一个判定必须点名它。
        os.makedirs(TMP, exist_ok=True)
        entry, tier = sorted(NOT_A_TIER)[-1]
        members = self.members[tier]
        self.assertNotIn(entry, self.joined[tier], "the counter-evidence has to land on a family that takes nothing")
        verdicts = {}
        for member in members:
            proc = run_gui(entry, *argv_for(member, takes_value(tier, member)))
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

        self.assertEqual(acceptance_problems(declared_of(entry, self.entries)), [],
                         "positive control: this family currently declares no rejected argument")
        smuggled = set(declared_of(entry, self.entries)) | {members[0]}
        problems = acceptance_problems(smuggled)
        self.assertTrue(problems, "after making that family declare one more rejected argument the verdict is still green => it spins on nothing")
        self.assertIn(members[0], problems[0])


class TheRequirednessIsAPerEntryFactTest(unittest.TestCase):
    """「必填」是每个入口自己的事实：不给 --model 时逐条点名拒绝或判定否，理由逐条写着。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.declared = read_declaration()
        cls.declares_model = {name: params for name, _visibility, params in cls.declared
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
        #   那三条读数（timeline_dump / viewport_dump / gizmo_dump）不在这一张表里：它们不是这个程序的
        #   入口了，它们的同一件事由下面 TheReadingsDeclareTheSameTiersTest 在算子面判。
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
        #   正控：给足了模型必须是**另一个**结论，否则「什么都拒」也能过这一条。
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
    """跨入口混用一律点名拒绝（rc=2），拒绝就是什么都没做：stdout 空、磁盘上没有产物。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        every = {member for tier in TIERS for member in read_group(tier)}
        cls.users = [name for name, _visibility, params in read_declaration()
                     if any(param in every for param in params)]

    def test_a_parameter_of_another_entry_is_refused_with_its_name(self):
        #   本族的那条反证：给那条读数喂一个只属于真窗口入口的参数（--shot）。它现在住在命令行那个
        #   程序里，拒绝那一句由那个程序按它自己的声明表说（rc=2、点名 --shot、点名那条读数）。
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
        #   输出那三项在数据路径入口上真的写；在真窗口/探针入口上无处可用 ⇒ 点名拒绝，
        #   而不是"收下却不用"。这一条同时钉住"参数组不是无脑全挂"。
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
        #   清单也走**本模块自己的**启动器（它把 Qt 的 bin 目录加进 PATH 并固定 offscreen）：
        #   直接 subprocess.run + dict(os.environ) 的话，判据会不会过就取决于跑它那台机器的
        #   环境里有没有 Qt —— 那正是"判据跟着环境走"：Qt6Core.dll 找不到时进程死在 0xC0000135。
        listed = run_gui("--help")
        self.assertEqual(listed.returncode, 0,
                         "mmdm_gui --help cannot even run itself (%s): %s"
                         % (os.path.basename(gui_environment().exe), text_of(listed)))
        for name in ("timeline_window", "timeline_probe"):
            help_text = run_gui("--help", name)
            self.assertEqual(help_text.returncode, 0,
                             "%s is a first-class entry, yet --help cannot produce its table: %s"
                             % (name, help_text.stderr))
        entry_listing_text(listed)  # 这一页先证明自己成形（短读具名抛出，不说产品）
        listing = text_of(listed)   # 折成一行：整屏帮助进失败理由会把点名的那一句盖掉
        for internal in ("timeline_probe",):
            self.assertNotIn(internal, listing,
                             "an internal entry shows up in the listing (its whole meaning is to stay out of the listing): %s" % listing)
        self.assertIn("timeline_window", listing, "the real window entry is one a user opens by hand, so it has to be in the listing")
        #   那条读数只剩**算子那个名字**：这个程序不认它当入口（rc≠0、清单里也没有），而命令行那个
        #   程序照样认得它（那是验收器械点名要调的那一条）。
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


ENTRY_ROW_INLINE = ENTRY_ROW


def inline_entry_params():
    """{入口名: 入口**自己**写在表里那几行} —— 不含拼进去的参数组（那是另一份声明）。"""
    with open(DECLARATION, encoding="utf-8") as handle:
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
        param = PARAM_DECL_ROW.match(line)
        if param is not None:
            out[entry].append(param.group("name"))
    return out


class TheReadingsDeclareTheSameTiersTest(unittest.TestCase):
    """那三条读数（命令行那个程序的内部算子）在**算子侧的参数表**上说同一件事。

    同一份判定的三条性质（与入口那一侧逐条同形）：接了某一层就**整层**接上（少一个成员就点名）；
    只接了一部分的要写清为什么接不了整层；一层都不接的也要写清为什么 —— 两向都对账，凡「说它不接
    却接了」与「接了却没说」都红。
    """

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
        """哪一条读数接了哪一层：整层 / 半份（要有理由）/ 一层都不接（要有理由），两向。"""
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
        #   反证一：模拟某一条读数只抄了半层（从它的表里摘掉一个成员），同一判定必须点名它。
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
        #   反证二：模拟某一条读数多声明了一个它不接受的成员（半份的另一种形状），同一判定必须点名它。
        victim = sorted(self.members["session_range_params"])[0]
        smuggled = {other: (set(params) | {victim} if other == "viewport_dump" else params)
                    for other, params in self.declared.items()}
        problems = self.tier_problems(smuggled)
        self.assertTrue(problems, "after making viewport_dump declare %r the verdict is still green => it spins on nothing" % victim)
        self.assertIn(victim, " ".join(problems))
        self.assertIn("viewport_dump", " ".join(problems))

    def test_a_reading_without_a_model_gives_its_own_verdict(self):
        #   同一件事在算子面上：每条读数自己说它没有模型时是什么结论（rc=2 拒绝 / rc=1 判否），
        #   而"给足了模型"必须是另一个结论 —— 否则「什么都拒」也能过。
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
