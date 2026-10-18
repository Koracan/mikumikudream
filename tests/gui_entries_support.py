#!/usr/bin/env python3
"""入口声明表与两段帮助的**读取器**：读 src/gui/entries.cpp（及其拼进来的参数组）与 --help 的文本。

这些函数**不是判据**：它们只把两份读数读成集合 / 表，判定住在用它们的模块里
（tests/test_87_gui_entries.py 那一族，以及 tests/test_88_viewport_entries.py 与
tests/test_89_session_source_group.py —— 后两条从 test_87 那一层拿这几个名字，所以它们住在
test_87 的命名空间里）。票 07 把两条判据模块并成一条时，这一份被拆出来：合起来的判据装不进
1500 行，而"读声明表 / 读帮助文本"本来就不是判据 —— 它与 switch_reset_support.py 那一族同形，
不进收集（文件名不是 test_*.py）。

读出来的每一格都是**声明自己的事实**，不在这里另抄一份：
* 一条入口的可见性、它拼进来的参数组（按声明顺序展开）、每个参数的必填与**吃不吃值**（takes_value）；
* 第一段帮助的入口清单（名字一行、说明缩进另起一行）与某个入口的参数表（"params:" 之后那些行）。
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

DECLARATION = os.path.join(ROOT, "src", "gui", "entries.cpp")
#   **参数组**：入口的参数表由若干份共享声明拼出来（src/gui/param_groups.cpp）。这里认出
#   「这个入口拼了哪几组」，并从那份声明里读它自己那几行 —— 所以拼出来的参数表也在判据射程里，
#   而不是"声明表里看不到、只有帮助渲染看得见"的一截。
GROUP_DECLARATION = os.path.join(ROOT, "src", "gui", "param_groups.cpp")

LIST_HEADING = "entries:"
PARAMS_HEADING = "params:"
#   清单的形状与 CLI 的算子清单（mmdm --help）一致：名字一行，那一句人话缩进 8 格另起一行。
#   两条正则都留着：只有名字没有说明、或说明没有名字，都读不成一份清单（listed_entries 当场报出来）。
LIST_NAME_ROW = re.compile(r"^ {2}(?P<name>[a-z][a-z0-9_]*)$")
LIST_SUMMARY_ROW = re.compile(r"^ {8}(?P<summary>\S.*)$")
PARAM_ROW = re.compile(r"^ {2}(?P<name>--[a-z][a-z0-9-]*) ")
#   帮助里"起行的长名" = 一行的行首是它（前面只有空白）。段与段粘在一起时它就不再起行，
#   于是这条读数顺带也是"每段自己起一行"的那一半形状。
ENTRY_LINE = re.compile(r"^[ \t]+(?P<name>--[a-z][a-z0-9-]*)\b")

#   声明表里的一条入口 / 一条参数（行首就是它，所以判据读的是那张表本身，不是测试里的名录）。
ENTRY_ROW = re.compile(
    r'^\s*\{"(?P<name>[a-z][a-z0-9_]*)",\s*EntryVisibility::(?P<visibility>Visible|Internal),')
#   参数名带连字符（与渲染出来的那一列、以及全仓长 flag 的写法同形），所以这一条要收连字符；
#   必填与**吃不吃值**也一起读出来：后者是声明自己的事实（"开关型参数只给名字"那条性质读它，
#   不是测试里另抄一份开关名录）。必填这一族不用，但同一条正则同时给两半读。
PARAM_DECL_ROW = re.compile(
    r'^\s*\{"(?P<name>[a-z][a-z0-9_-]*)",\s*(?P<required>true|false),\s*(?P<takes_value>true|false),')
#   **某一层里的那一项**（member_param）：只实现了某一层里一项的族用它 —— 它返回的是那份共享
#   声明里的那一行，所以调用点上没有自己的名字 / 必填 / 帮助句。声明读取器要认得这一种拼法，
#   否则那张表读出来就少了那一项（帮助渲染出来的那几行会比声明多）。
MEMBER_CALL = re.compile(r'member_param\("(?P<tier>[a-z_]+)",\s*"(?P<member>[a-z0-9-]+)"\)')
#   拼进来的参数组**今天有哪些**：名字与 src/gui/param_groups.cpp 里那份声明一一对上。不在这份词表里的
#   拼法读不出来（那几条参数会从声明那份读数里消失），所以「再把它加回来」这件事有两只手当场判：词表
#   没学会一个新组 ⇒ test_87 的"渲染出来的那套 == 声明的那套"两向判据点名那几条参数（渲染多、声明少）；
#   写进词表而声明里没有它 ⇒ read_group_rows 当场抛（点名那个组不在那份声明里）。play_params /
#   output_params 是与那三条 dump 入口一起死的：今天没有任何入口声明再拼它们，所以它们不留在这份词表里
#   —— 一条读者词汇表列着一个已经不存在的组，就是它与事实脱钩的样子。
GROUP_CALL = re.compile(
    r"\b(?P<group>session_source_params|session_range_params|session_load_params|scrub_params|viewport_params)\(")
#   旧拼写（那几条入口自己声明的）只写在那个条入口的声明里，所以这里读的是声明，不是手拼。
LEGACY_ROW = re.compile(r'\{"(?P<flag>--[a-z][a-z0-9-]*)",\s*"(?P<parameter>[a-z0-9-]*)",')


def fold(text):
    """一行的摘要。runner 把失败理由取成「traceback 里最后一条顶格的行」：理由里塞一段
    多行输出，那一行就会被最后一句 Qt 警告盖住，判据判了什么就看不见了。"""
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:600]


def read_group_rows(name, path=GROUP_DECLARATION):
    """一份参数组自己那几行：[(名字, 吃不吃值)]（入口把它拼进参数表，所以它也是「声明」）。"""
    with open(path, encoding="utf-8") as handle:
        lines = handle.read().split("\n")
    start = None
    for index, line in enumerate(lines):
        if line.startswith("const std::vector<EntryParam>& %s(" % name):
            start = index
            break
    if start is None:
        raise AssertionError("the parameter group %s is not declared in %s" % (name, path))
    rows = []
    for line in lines[start + 1:]:
        if line.strip() == "};":
            break
        param = PARAM_DECL_ROW.match(line)
        if param is not None:
            rows.append((param.group("name"), param.group("takes_value") == "true"))
    return rows


def read_group(name, path=GROUP_DECLARATION):
    """一份参数组自己那几行的**名字**（名字之外那一格由 read_group_rows 给，判据从同一处读）。"""
    return [param for param, _takes_value in read_group_rows(name, path)]


def declaration_rows(path=DECLARATION, groups=GROUP_DECLARATION):
    """-> [(入口, 可见性, [(参数, 吃不吃值), ...])]：那张声明表（帮助渲染与 argv 解析读的是它）。

    拼进来的参数组按**声明顺序**插在它出现的那一处 —— 于是读出来的顺序就是入口真正的顺序。
    这是"这个程序声明了什么"的**唯一**读法：名字、可见性、以及每个参数吃不吃值（后者是票 07
    要的那一格：测试不再另抄一份开关名录）。
    """
    with open(path, encoding="utf-8") as handle:
        body = handle.read()
    rows = []
    tiers = {}
    for line in body.split("\n"):
        entry = ENTRY_ROW.match(line)
        if entry is not None:
            rows.append([entry.group("name"), entry.group("visibility"), []])
            continue
        if not rows:
            continue
        for group in GROUP_CALL.finditer(line):
            rows[-1][2].extend(read_group_rows(group.group("group"), groups))
        for one in MEMBER_CALL.finditer(line):
            tier, member = one.group("tier"), one.group("member")
            if tier not in tiers:
                tiers[tier] = dict(read_group_rows(tier, groups))
            if member not in tiers[tier]:
                raise AssertionError("the parameter %r is not declared in the group %r of %s"
                                     % (member, tier, groups))
            rows[-1][2].append((member, tiers[tier][member]))
        param = PARAM_DECL_ROW.match(line)
        if param is not None:
            rows[-1][2].append((param.group("name"), param.group("takes_value") == "true"))
    return [(name, visibility, params) for name, visibility, params in rows]


def read_declaration(path=DECLARATION, groups=GROUP_DECLARATION):
    """-> [(名字, 可见性, [参数, ...])]：那张声明表的名字面（"吃不吃值"那一格见 declared_flags）。"""
    return [(name, visibility, [param for param, _takes_value in params])
            for name, visibility, params in declaration_rows(path, groups)]


def declared_flags(path=DECLARATION, groups=GROUP_DECLARATION):
    """声明里写着**不吃值**的那些参数（takes_value=false）：照着声明跑一遍时只给它们名字。

    这是"哪些参数是开关"的**唯一**来源（票 07）：测试先前手抄过一份开关名录，那就是同一件事的
    第二个来源 —— 而声明里本来就有这一格。
    """
    return {param for _name, _visibility, params in declaration_rows(path, groups)
            for param, takes_value in params if not takes_value}


def declared_legacy_flags(path=DECLARATION):
    """那几条入口自己声明的旧拼写（读声明表，不是扫源码里的引号）。"""
    with open(path, encoding="utf-8") as handle:
        return [match.group("flag") for match in LEGACY_ROW.finditer(handle.read())]


def block_after(text, heading):
    """那一段标题之后的行（到第一个空行为止）。"""
    lines = text.split("\n")
    if heading not in lines:
        raise AssertionError("stdout has no %r section: %s" % (heading, text[:2000]))
    at = lines.index(heading)
    out = []
    for line in lines[at + 1:]:
        if not line.strip():
            break
        out.append(line)
    return out


def listed_entries(help_stdout):
    """--help 的入口清单：{入口名: 那一句人话}。名字一行、说明在它下一行；多一行少一行都要看得见。

    交进来的文本必须是**已经证明过成形**的那一份（tests/api_json_support.py 的 `entry_listing_text`）：
    这一份只把文本读成表，它分不开「产品少列了一个入口」与「这一趟读少了字节」—— 少了说明行时它把名字
    收下、把那句人话留空，于是那一页看起来仍然是一份清单。
    """
    rows = block_after(help_stdout, LIST_HEADING)
    out = {}
    current = None
    for line in rows:
        name_match = LIST_NAME_ROW.match(line)
        if name_match is not None:
            name = name_match.group("name")
            if name in out:
                raise AssertionError("the entry %r appears twice in the list" % name)
            out[name] = ""
            current = name
            continue
        summary_match = LIST_SUMMARY_ROW.match(line)
        if summary_match is not None and current is not None and not out[current]:
            out[current] = summary_match.group("summary")
            continue
        raise AssertionError("a line of the list is neither an entry name nor the sentence under it: %r (list: %s"
                             % (line, "\n".join(rows)))
    return out


def rendered_params(entry_help):
    """--help <入口> 渲染出来的参数名集合（声明为空的入口渲染出 '(none)'，那也是一个读数）。

    与 `listed_entries` 同一条约定：交进来的文本必须是**已经证明过成形**的那一份（`entry_page_text`），
    否则「这一页少了一行」在这里读起来与「产品没渲染那个参数」一模一样。
    """
    out = []
    for line in block_after(entry_help, PARAMS_HEADING):
        match = PARAM_ROW.match(line)
        if match is None:
            if line.strip() == "(none)" and not out:
                return []
            raise AssertionError("a line of the parameter table is not 'parameter name ...': %r" % line)
        out.append(match.group("name")[2:])
    return out
