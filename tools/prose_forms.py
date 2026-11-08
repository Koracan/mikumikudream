#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三份散文源共用的那一套判据，与那一处行内注入（一份实现）。

三份随包文档（SKILL / PYTHON-API / CONTROL-PORT）各自把输入分成两半：`--api-json` 报的那一份出口，
以及与渲染器**并排**的散文源。这一份装的是"散文源那一半"的规矩 —— 那几条判据**只许有这一处实现**，
三个渲染器（api_doc / skill_doc / control_port_doc）与它们的判据读的都是这里：

  * **骨架对账**（skeleton_problems）：散文源的 `## ` 标题（顺序在内）必须等于渲染器自己钉住的那一份
    节表 —— 节表住在渲染器里（文档有哪几节是文档的形状），散文源给出顺序；
  * **散文里不许有数字**（prose_number_problems）：那几格数只许由出口渲染进来；
  * **散文里不许有表格行**（prose_table_problems）：表整段由出口渲染，名字只能经渲染进到文档里；
  * **名字必须来自出口**（prose_name_problems）：散文源里写成**反引号**的 token 认，对照集合由出口
    构造（export_names），出口声明过的名字一个都不许手写在散文里 —— 要写它就用注入；
  * **注入那一半**（inline_problems）：散文里每一个行内 marker 的键都要在出口里找得到 —— 出口不报
    那个键的时候，名字那一类渲染回填散文写的那一个、这一条把"这份文本里写着一个这个二进制没有的
    名字"判红并点名，数那一类渲染那一步就抛（见下）。

"名字"那条边界写在 export_names 上面。判据认的是**一个反引号块里的那一个 token 整串相等**，所以
命令与路径那样的一串（`mmdm-mcp run -`、`./PYTHON-API.md`）不会被拆开去撞一个个名字。

**围栏代码块是唯一例外**（fenced_lines）：围栏块里的数字与代码里的名字不判 —— 那段示例的价值就是它
真的跑得通，判它的是**执行**（判据把围栏块那几行原样喂给程序），往里塞注入会改掉被判据真跑的那串
字节。例外只对围栏块成立：散文行里手写一个数字或一个名字照样红（正反两条都住在 tests 里），而且
围栏块必须成对（prose_fence_problems）—— 一个没关上的围栏块会把文件剩下的部分整片划进例外里。

**注入两处形状，一处实现**：

  * **整段注入**：`{{名字}}` **独占一行**，那一行换成出口里的一整段（一张表 / 一族小节 / 一个值）。
    这一族由各渲染器自己处理（每个渲染器认识的名字表都不一样，见那边的 MARKERS）；
  * **行内注入**：`{{类:键}}` 写在句子中间（expand_inline）—— 句子中间点名与报一个数都走它，
    整份仓库只此一处写法。散文写的是**哪一格**（类 + 键），回填的是出口自己的拼法，所以"这一句里
    点着的名"来自出口。出口不报那个键的时候：名字那一类回填散文写的那一个，由 inline_problems 判红
    并点名那一行与那个键（那份文本里于是写着一个这个二进制没有的名字）；数那一类抛并点名它 —— 散文
    里一个数字都不许有，它写不出那一个数。

两类形状不许混：不带分隔符的 marker 出现在一行中间 ⇒ 抛（那是作者写错了形状，不是"少渲染一段"）。
"""

import re

# ---- 形状（三份散文源与三个渲染器读的是同一组常量）----

#: 注入那两处形状共用的外壳。
MARKER_PREFIX = "{{"
MARKER_SUFFIX = "}}"
#: 行内那一处的类与键之间的分隔符：`{{类:键}}`。整段 marker 的名字里**没有**它。
INLINE_SEPARATOR = ":"
#: 围栏代码块那两行定界符（那条例外只对围栏块成立，见 fenced_lines）。
FENCE = "```"
#: 一节那一行（骨架对账按它读）。
GROUP_PREFIX = "## "

#: 判词里那两处写法的样子（渲染器抛的时候用的是同一对字符串）。
BLOCK_SHAPE = MARKER_PREFIX + "<name>" + MARKER_SUFFIX
INLINE_SHAPE = MARKER_PREFIX + "<kind>" + INLINE_SEPARATOR + "<key>" + MARKER_SUFFIX

#: 数字：一段连续的数字（"散文里手写了一格数"按它判）。
DIGITS = re.compile(r"[0-9]+")
#: 散文源里写成反引号的那种 token（名字按它认）。
BACKTICKED = re.compile("`([^`]*)`")
#: 一个 marker 的整段（`{{…}}` 里不再套一层）。
MARKER_SPAN = re.compile(re.escape(MARKER_PREFIX) + "[^{}]*" + re.escape(MARKER_SUFFIX))


def _lines(prose):
    """散文源的每一行（判据那一侧读的都是这一串）。"""
    return [str(line) for line in prose]


def _unmarked(text):
    """把这一串里的每一个 marker 整段抹掉（判数字时"marker 之外"才数）。"""
    return MARKER_SPAN.sub("", str(text))


# ============================ 那两处形状 ============================

def is_inline_marker(text):
    """这一小段是不是**行内**那一处注入（`{{类:键}}`）。"""
    stripped = str(text).strip()
    if not (stripped.startswith(MARKER_PREFIX) and stripped.endswith(MARKER_SUFFIX)):
        return False
    return INLINE_SEPARATOR in stripped[len(MARKER_PREFIX):-len(MARKER_SUFFIX)]


def is_block_marker(line):
    """这一行是不是**整段**注入那一处的 marker（`{{名字}}` 独占一行）。"""
    stripped = str(line).strip()
    return (stripped.startswith(MARKER_PREFIX) and stripped.endswith(MARKER_SUFFIX)
            and not is_inline_marker(stripped))


def block_marker_name(line):
    """整段 marker 那一个名字（`{{name}}` -> name）。"""
    stripped = str(line).strip()
    return stripped[len(MARKER_PREFIX):-len(MARKER_SUFFIX)].strip()


def inline_parts(text):
    """`{{类:键}}` -> (类, 键)。"""
    stripped = str(text).strip()
    body = stripped[len(MARKER_PREFIX):-len(MARKER_SUFFIX)]
    kind, _separator, key = body.partition(INLINE_SEPARATOR)
    return kind.strip(), key.strip()


def fenced_lines(prose):
    """散文源里每一行是不是**围栏代码块里的内容**（围栏那两行自己不算）-> [bool]。

    为什么要问这一句：围栏块里的数字与名字不判（那是会不会跑的示例，不是散文行）；这条判据的读法
    与那条例外的范围必须是同一处，两处各读一份的话，"例外宽到盖住散文行"就看不出来。
    """
    inside = []
    opened = False
    for line in _lines(prose):
        stripped = line.strip()
        if not opened:
            if stripped.startswith(FENCE):
                opened = True
            inside.append(False)
            continue
        if stripped == FENCE:
            opened = False
            inside.append(False)
            continue
        inside.append(True)
    return inside


# ============================ 四条判据 ============================

def skeleton_problems(sections, prose, label, text=None):
    """骨架对账：散文源的 `## ` 标题（顺序在内）== 渲染器钉住的那一份节表 -> [点名的行]（空 = 一致）。

    text 给定则连渲染出来的那一份一起判（控制端口那份文档的骨架就是散文源的骨架：两边是同一串标题）。
    api_doc 那一边不给 text —— 它的骨架随前端变（不走窗口的前端里界面层那一组整块不渲染）。
    """
    wanted = [str(section) for section in sections]
    problems = []
    source = [line for line in _lines(prose) if line.startswith(GROUP_PREFIX)]
    if source != wanted:
        problems.append("%s-skeleton: the prose source's sections are %r, they have to be the same %d in"
                        " the same order: %r" % (label, source, len(wanted), wanted))
    if text is not None:
        found = [line for line in str(text).splitlines() if line.startswith(GROUP_PREFIX)]
        if found != wanted:
            problems.append("%s-skeleton: the document's sections are %r, this document has exactly %d"
                            " of them in this order: %r" % (label, found, len(wanted), wanted))
    return problems


def prose_fence_problems(prose, label):
    """围栏块那两行成不成对 -> [点名的行]（空 = 成对）。

    为什么连这一条也判：一个**没关上**的围栏块会让文件剩下的每一行都落进"围栏块里不判"那条例外里
    —— 那正是"例外宽到覆盖散文行"。这一条把那种写法判红，例外就宽不出围栏块之外。
    """
    problems = []
    opened_at = None
    for number, line in enumerate(_lines(prose), 1):
        if not str(line).strip().startswith(FENCE):
            continue
        opened_at = None if opened_at is not None else number
    if opened_at is not None:
        problems.append("%s-prose-fence: line %d of the prose source opens a fenced block that is never"
                        " closed; the rest of the file would then be exempt from the number and the name"
                        " criteria, and that exemption belongs to the block alone" % (label, opened_at))
    return problems


def prose_number_problems(prose, label):
    """散文源里**一个数字都不许有**（marker 之外、围栏块之外）-> [点名的行]（空 = 一个都没有）。

    协议号、版本号与那几格数里都有数字，所以同一条判据连着它们一起判：它们整段由出口渲染。
    """
    problems = []
    inside = fenced_lines(prose)
    for number, line in enumerate(_lines(prose), 1):
        if inside[number - 1]:
            continue
        found = DIGITS.findall(_unmarked(line))
        if found:
            problems.append("%s-prose-number: line %d of the prose source carries the number %s; every"
                            " number this document shows is rendered from the machine-readable export,"
                            " not written in the prose: %r"
                            % (label, number, ", ".join(found), line.strip()[:80]))
    return problems


def prose_table_problems(prose, label, headers):
    """散文源里**一行表格都不许有** -> [点名的行]（空 = 一行都没有）。

    表整段由出口渲染（表头、分隔行、每一格），所以散文里长出一行表格就是"名字手抄了一份"。
    """
    problems = []
    for number, line in enumerate(_lines(prose), 1):
        stripped = line.strip()
        if stripped.startswith("|"):
            problems.append("%s-prose-table: line %d of the prose source is a table row (%r): the tables"
                            " live in the export and are rendered into the document"
                            % (label, number, stripped[:60]))
        elif stripped in headers:
            problems.append("%s-prose-table: line %d of the prose source repeats the table header %r:"
                            " that table belongs to the export" % (label, number, stripped))
    return problems


# ---- 对照集合：由出口构造（不手抄任何名单）----

def export_names(payload):
    """出口**声明过**的那些名字 -> set（"名字必须来自出口"这条判据的对照集合）。

    进这个集合的只有出口自己报出来的名字：

      * 算子名（每一条的 `name`，可见与内部都收 —— 出口报了就是它声明过的名字）；
      * 模块名与模块入口名（出口那一块模块的 `name` 与它那族 `entries`）；
      * 异常名（那一块模块的 `refusals` 里的 `exception`）；
      * 参数名：**带与不带**那两个横线都收（散文里两种写法都有：`--preview` 与 `preview`）；
      * 闭集取值名（参数自己声明了的 `values`）；
      * 控制端口那几个请求名（`control_port.ops[].op`）；
      * 信封的块词汇（`control_port.blocks[].name`）：一条**答一块读数**的请求的名字就是它那一块
        的名字，而这份词汇两份出口里逐条相同（它是线那一侧的字汇），所以没有界面层的前端上也报得出
        它 —— 散文里写得出这几个名字（行内注入那一半的 op 类找法与此同源）；
      * 每一张字段表的字段名（`*_fields[].name`）与那两条常量的名字（连接上限与轮询间隔）。

    **不进**这个集合的：程序名（`mmdm.exe` / `MikuMikuDream.exe`）、包装程序的名字（`mmdm-mcp`）、
    路径（`./PYTHON-API.md`）、环境变量名（`PATH`）、标志拼法（`--help` / `--api-json`）—— 它们
    不是出口声明的名字，散文里写它们不该红。判据认的是"一个反引号块里的那一个 token 整串相等"，
    所以 `mmdm-mcp run -` 那样的一串命令也不会被拆开去撞 `run`。
    """
    payload = payload if isinstance(payload, dict) else {}
    names = set()

    def add(row, field):
        if isinstance(row, dict):
            names.add(str(row.get(field, "")))

    for entry in payload.get("operators") or []:
        if not isinstance(entry, dict):
            continue
        names.add(str(entry.get("name", "")))
        for param in entry.get("params") or []:
            if not isinstance(param, dict):
                continue
            name = str(param.get("name", ""))
            names.add(name)
            names.add("--" + name)
            for value in param.get("values") or []:
                names.add(str(value))
    block = payload.get("python_module")
    if isinstance(block, dict):
        names.add(str(block.get("name", "")))
        for entry in block.get("entries") or []:
            add(entry, "name")
        for row in block.get("refusals") or []:
            add(row, "exception")
    block = payload.get("control_port")
    if isinstance(block, dict):
        for row in block.get("requests") or []:
            add(row, "type")
        for row in block.get("ops") or []:
            add(row, "op")
        for row in block.get("blocks") or []:
            add(row, "name")
        for key, table in block.items():
            if not key.endswith("_fields") or not isinstance(table, list):
                continue
            for field in table:
                add(field, "name")
        for key in ("max_clients", "poll_interval_ms"):
            names.add(key)
    names.discard("")
    return names


def prose_name_problems(prose, payload, label):
    """散文源里**一个出口声明过的名字都不许有** -> [点名的行]（空 = 一个都没有）。

    "名字"按散文源里写成**反引号**的那种 token 认：一个反引号块里那一串（去掉行内注入那几段之后）
    整串等于出口声明过的一个名字 ⇒ 红，并点名那一行与那个名字。要写它就用注入：整段那一处
    （`{{名字}}` 独占一行）或句子中间那一处（`{{类:键}}`）。
    """
    names = export_names(payload)
    problems = []
    inside = fenced_lines(prose)
    for number, line in enumerate(_lines(prose), 1):
        if inside[number - 1]:
            continue
        for token in BACKTICKED.findall(line):
            written = _unmarked(token).strip()
            if written and written in names:
                problems.append("%s-prose-name: line %d of the prose source names %s in backticks;"
                                " every name this document shows is rendered from the machine-readable"
                                " export, so a name goes in as a marker (%s or %s): %r"
                                % (label, number, written, BLOCK_SHAPE, INLINE_SHAPE, line.strip()[:80]))
    return problems


# ============================ 行内注入（一处实现）============================

#: 行内那一处的**类**：它说的是"在出口的哪一堆东西里找那个键"。这个表是闭的 —— 多一类就是多一处
#: 找法（见下面那几个 lookup）。名字那几类回填出口自己的拼法，退出码那一类回填出口给的那个数。
INLINE_KIND_MODULE = "module"
INLINE_KIND_MODULE_ENTRY = "module_entry"
INLINE_KIND_OPERATOR = "operator"
INLINE_KIND_PARAMETER = "parameter"
INLINE_KIND_VALUE = "value"
INLINE_KIND_OP = "op"
INLINE_KIND_FIELD = "field"
INLINE_KIND_EXIT_CODE = "exit_code"


def _module_blocks(payload):
    """出口里那一块模块（随包只有一个内嵌模块）-> [那一块]；出口没报它 -> []。"""
    payload = payload if isinstance(payload, dict) else {}
    return [block for block in (payload.get("python_module"),) if isinstance(block, dict)]


def _rows(rows):
    return [row for row in rows or [] if isinstance(row, dict)]


def _operator_rows(payload):
    payload = payload if isinstance(payload, dict) else {}
    return _rows(payload.get("operators"))


def _control_port_block(payload):
    payload = payload if isinstance(payload, dict) else {}
    block = payload.get("control_port")
    return block if isinstance(block, dict) else {}


def _named(rows, key):
    """那几行里名字等于 key 的那一个 -> 出口自己的拼法；没有 -> None。"""
    for row in rows:
        name = str(row.get("name", ""))
        if name == key:
            return name
    return None


def _inline_module(payload, key):
    for block in _module_blocks(payload):
        if str(block.get("name", "")) == key:
            return str(block.get("name", ""))
    return None


def _inline_module_entry(payload, key):
    for block in _module_blocks(payload):
        found = _named(_rows(block.get("entries")), key)
        if found is not None:
            return found
    return None


def _inline_operator(payload, key):
    return _named(_operator_rows(payload), key)


def _inline_parameter(payload, key):
    """参数名：出口里那一格不带横线，散文里参数都是带横线写的，所以回填的是带横线的那一个拼法。"""
    for row in _operator_rows(payload):
        found = _named(_rows(row.get("params")), key)
        if found is not None:
            return "--" + found
    return None


def _inline_value(payload, key):
    """闭集取值名：在哪一条参数底下声明过就在哪一条底下找（不猜类型，只认出口报过的串）。"""
    for row in _operator_rows(payload):
        for param in _rows(row.get("params")):
            for value in param.get("values") or []:
                if str(value) == key:
                    return str(value)
    return None


def _inline_op(payload, key):
    """控制端口那几个请求名（出口里是 `ops[].op`）。

    一条**答一块读数**的请求（窗口读数 / 活控件读数 / 分相累计）在信封里就是它那一块的名字，而那份
    块词汇（`blocks[].name`）两份出口里逐条相同 —— 所以这里两处都找：那份词汇报过的名字就是那条
    请求的名字，而"这一台宿主收不收它"是另一件事（那一件报在 `ops` 里）。
    """
    block = _control_port_block(payload)
    for row in _rows(block.get("requests")):
        if str(row.get("type", "")) == key:
            return str(row.get("type", ""))
    for row in _rows(block.get("ops")):
        if str(row.get("op", "")) == key:
            return str(row.get("op", ""))
    for row in _rows(block.get("blocks")):
        if str(row.get("name", "")) == key:
            return str(row.get("name", ""))
    return None


def _inline_field(payload, key):
    """答案的格子名：找法与 export_names 收的那一族同源（控制端口下每一张 `*_fields` 表）。"""
    block = _control_port_block(payload)
    for name, table in block.items():
        if not name.endswith("_fields") or not isinstance(table, list):
            continue
        found = _named(_rows(table), key)
        if found is not None:
            return found
    return None


def _inline_exit_code(payload, key):
    """退出码：出口没有别的把柄抓住一个码，所以键是那一格**结果名**（`outcomes` 里那一个），
    回填的是出口给那个结果的那个码。"""
    payload = payload if isinstance(payload, dict) else {}
    for entry in _rows(payload.get("exit_codes")):
        outcomes = [part.strip() for part in str(entry.get("outcomes", "")).split("|")]
        if key in outcomes:
            return str(entry.get("code", ""))
    return None


#: 行内那一处的类 -> (它在出口里怎么找, 它回填的是不是一个**数**)。顺序 = 判词里列它们的顺序。
#: 那个"是不是数"的位说的是回填那一格的**种类**：名字那一类散文自己写得出（所以出口不报那个键
#: 的时候，渲染回填散文写的那一个、由判据点红），数那一类散文写不出（散文里一个数字都不许有），
#: 所以出口不报它的时候只能抛。
INLINE_LOOKUPS = (
    (INLINE_KIND_MODULE, _inline_module, False),
    (INLINE_KIND_MODULE_ENTRY, _inline_module_entry, False),
    (INLINE_KIND_OPERATOR, _inline_operator, False),
    (INLINE_KIND_PARAMETER, _inline_parameter, False),
    (INLINE_KIND_VALUE, _inline_value, False),
    (INLINE_KIND_OP, _inline_op, False),
    (INLINE_KIND_FIELD, _inline_field, False),
    (INLINE_KIND_EXIT_CODE, _inline_exit_code, True),
)


def inline_lookup(payload, kind, key):
    """(类, 键) 在出口里那一格 -> (回填的文本, 是不是一个数)；类不认识 -> 抛并点名它。

    这是**这一处**找法（渲染与判据读的是同一个函数）：出口不报那个键 -> (None, 是不是数) ——
    渲染那一边与判据那一边各自按自己的规矩处置它（见 inline_text / inline_problems）。
    """
    found = inline_lookup_or_none(payload, kind, key)
    if found is None:
        raise ValueError(_unknown_kind_message(kind, key))
    return found


def _unknown_kind_message(kind, key):
    return ("the prose source writes the inline marker %s%s%s%s%s, which this renderer does not know"
            " (it knows: %s)" % (MARKER_PREFIX, kind, INLINE_SEPARATOR, key, MARKER_SUFFIX,
                                 ", ".join(name for name, _lookup, _is_number in INLINE_LOOKUPS)))


def inline_lookup_or_none(payload, kind, key):
    """(类, 键) 在出口里那一格 -> (回填的文本, 是不是一个数)；**类不认识 -> None**。

    判据那一侧读这一个（它要的是一条**点名的判词**，不是抛）："这个类不认识"与"出口不报那个键"在那
    一边是两条不同的判词，所以两者在这里也分得开（后者是 (None, 是不是数)，前者整个是 None）。
    """
    for known, lookup, is_number in INLINE_LOOKUPS:
        if kind == known:
            return lookup(payload, key), is_number
    return None


def inline_text(payload, kind, key):
    """行内那一处注入换成的那一个名字 / 那一个数。

    出口报着那个键 -> 回填**出口自己的拼法**（散文里那个键是"哪一格"的把柄，不是那个名字的抄本）；
    出口不报它、而它回填的是一个**数** -> 抛并点名那个类与那个键 —— 散文里一个数字都不许有，所以
    散文写不出它，没有第二个拼法可以回填。
    """
    found, is_number = inline_lookup(payload, kind, key)
    if found is not None:
        return found
    if is_number:
        raise ValueError("the prose source writes the inline marker %s%s%s%s%s and the machine-readable"
                         " export reports no %s by that key; a marker that renders a number has nothing"
                         " the prose could carry instead (the prose writes no digit at all), so it"
                         " cannot be rendered"
                         % (MARKER_PREFIX, kind, INLINE_SEPARATOR, key, MARKER_SUFFIX, kind))
    return key


def inline_problems(prose, payload, label):
    """散文源里每一个行内 marker 的键都要在出口里找得到 -> [点名的行]（空 = 每一个都找得到）。

    这一条是"名字必须来自出口"那一条在**注入那一半**上的另一半：散文写的是"哪一格"，回填的是出口
    自己的拼法。出口不报那个键的时候，渲染回填的是**散文写的那一个**（那句话照样读得通），于是那份
    文档里就出现了一个这个二进制没有的名字：这一条把它判红并点名那一行与那个键（渲染那一步不抛 ——
    要判的正是"那份文本里写着什么"）。
    """
    problems = []
    for number, line in enumerate(_lines(prose), 1):
        for match in MARKER_SPAN.finditer(line):
            span = match.group(0)
            if not is_inline_marker(span):
                continue
            kind, key = inline_parts(span)
            found = inline_lookup_or_none(payload, kind, key)
            if found is None:
                problems.append("%s-prose-marker: line %d of the prose source: %s"
                                % (label, number, _unknown_kind_message(kind, key)))
                continue
            if found[0] is None:
                problems.append("%s-prose-marker: line %d of the prose source writes the inline marker %s"
                                " and the machine-readable export reports no %s by that key; the sentence"
                                " then shows the name the prose wrote, which this binary does not have: %r"
                                % (label, number, span, kind, line.strip()[:80]))
    return problems


def expand_inline(payload, line):
    """把这一行里**行内**那一处注入换成出口里那一个名字 / 那一个数（行内注入只有这一处实现）。

    整段 marker（{{名字}} 独占一行）不在这里处理：那一族由各渲染器自己负责（每个渲染器认识的名字表
    都不一样），这一处只管句子中间那一处。两类形状混用 -> 抛。

    出口不报那个键的时候：名字那一类回填**散文写的那一个**（那句话照样读得通，inline_problems 会把
    "这份文本里写着一个这个二进制没有的名字"判红），数那一类抛（散文里一个数字都不许有，写不出它）。
    """
    text = str(line)
    if MARKER_SPAN.search(text) is None:
        return text
    out = []
    index = 0
    for match in MARKER_SPAN.finditer(text):
        span = match.group(0)
        if not is_inline_marker(span):
            if span == text.strip():
                continue        # 整段 marker 独占一行：那一族由各渲染器自己处理
            raise ValueError("the prose source carries the marker %s in the middle of a line: a marker"
                             " without a %s belongs on a line of its own, and the inline shape is %s"
                             % (span, INLINE_SEPARATOR, INLINE_SHAPE))
        out.append(text[index:match.start()])
        out.append(inline_text(payload, *inline_parts(span)))
        index = match.end()
    out.append(text[index:])
    return "".join(out)
