#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内那份 Python API 文档：**渲染**与**判据**用的同一个形状（一份实现）。

它整份内容只来自两处：`--api-json` 报的那份 JSON（本文件的 api_doc_text(payload)），以及与渲染器
**并排**的散文源 tools/api_doc_prose.md。**打包那一趟读的是窗口那个程序**的那一份
（`MikuMikuDream.exe --api-json`）：它报的是这一版**全部**的算子（界面层注册的那几条也在里面），
所以文档里写得出窗口那一侧的名字 —— 命令行那一份里没有那几条。**没有生成时间、没有绝对路径、版本
字面量只有一处**（= 出口报的那个），所以同一次构建渲染两次逐字节相同，它才能进便携包而不让包变得
不可复现。

**这个文件里没有一句人话**：骨架（五个组标题与它下面那几条固定小节的标题，顺序 = 文档顺序）与出口
给不出的每一句话都住在散文源里；出口注入的地方立 marker（独占一行，形状与那份控制端口文档同一族
`{{名字}}`）：

  * 那几个名字各换出出口里的一小块（版本与形状号那两行、入口表、退出码表、拒绝表、逐算子那几节）；
  * 名字不认识 -> 抛并点名它，且列出它认识的那些（见 MARKERS）：散文源里长出一个新 marker 而渲染器
    不认识它，不能悄悄少渲染一段。

散文源里还有一类话（形状 `<!-- 名字: 那句话 -->`，见 held_lines）：SKILL 索引里那四句话
（`skill/<entry 名>`，一句话跟着它那一节走）**不进这份文档**，由 SKILL 那一侧的读者去读；参数表
取值那一栏为空时那一句（`values/open`）**进**这份文档 —— 它是那一类"出口给不出的话"里唯一落进
表格的一格，读法只有一处（见 open_values_sentence / param_values_cell）。

读散文源时**按行归一化**（`splitlines()`）再用 LF 拼回去，与另外两份散文源（控制端口的、SKILL 的）
同一形状：同一份内容在任何检出配置下渲染出同一串字节（散文源本身落在 tools/ 那条确定行尾规则下）。

散文源那一半另有一组**结构上的规矩**，三份散文源共用那一处实现（tools/prose_forms.py），判据也读它：

  * 骨架对账：散文源的 `## ` 标题（顺序在内）必须等于 API_DOC_SECTIONS；
  * 一个数字都不许有（marker 之外、围栏块之外）；
  * 一行表格都不许有；
  * 一个出口声明过的名字都不许写成反引号 token —— 名字要么不写、要么经注入进来。

句子中间点名与报一个数走**行内**那一处注入 `{{类:键}}`（整段那一处是 `{{名字}}` 独占一行，走上面
那一族）：它与整段注入同一处实现（prose_forms.expand_inline），回填的是**出口自己报的那一个名字 /
那一个数**（散文写的是"哪一格"）。出口里按类与键找不到它的时候：名字那一类回填散文写的那一个，
由 prose_forms.inline_problems 判红并点名那一行与那个键（那份文本里于是写着一个这个二进制没有的
名字）；数那一类抛并点名它 —— 散文里一个数字都不许有。围栏块里那段示例是那四条里唯一的例外：它
真的会被跑（判据把围栏块那几行原样喂给程序），里面的数字与代码里的名字因此不判。

为什么"渲染"与"判据"必须共用这一份：文档是从出口渲染的，所以"加一个算子忘了写文档"这件事
只可能以**另一种**方式发生（判据读的是另一套解析）。两套形状各写一份的话，"文档漏了一个算子"
永远判不出来 —— 于是这里给出 api_doc_problems(payload, text, prose=None)：它把文档解析回结构，与
出口**双向**对账（少一节 / 多一节 / 少一个参数 / 少一条 entry 的用法介绍都点名是哪一条），也与
散文源对账（散文源里那一条 entry 的用法介绍出口没报 -> 红并点名它）。prose 给定则判给定那一份
（判据的反证用它，不必去改磁盘上那份散文源）—— 与 control_port_doc 那个口子同形。

逐算子那一节有一个渲染函数（_operator_section_lines）：可见的那一份文档与内部的那一份文档只差一个
过滤器（keep = is_visible_operator / is_internal_operator），所以"两份文档的节形状"不会有第二份
写法。那一节最后一行是可写面：值只来自出口每一条算子的 writes 格（writes_cell），
散文源里没有第二份读/做表，出口不报那一格时渲染抛并点名它。

用法：

    text = api_doc_text(payload)               # 打包时写进暂存目录
    problems = api_doc_problems(payload, text) # 判据（空列表 = 一致）
    internal = api_doc_text(payload, keep=is_internal_operator)   # 内部的那一份（见 api_doc_internal.py）
"""

import io
import os

import package_names
import prose_forms

#: 包内路径：与 README 同层的一个目录（docs/）。
API_DOC_DIR = "docs"
API_DOC_NAME = "PYTHON-API.md"
API_DOC_PATH = "%s/%s" % (API_DOC_DIR, API_DOC_NAME)

#: 生成器键（打包脚本按它认"这一份是渲染出来的"；repo:<路径> 那一族是按字节搬）。
GENERATED_API_JSON_DOC = "api-json"

#: 散文源：与渲染器**并排**（不是 docs/：那里只讲环境与构建；名字按渲染器叫 api_doc_prose.md）。
#: 它装的是整份文档的骨架（五个组标题与那几条固定小节的标题）与出口给不出的每一句话；名字与
#: 出口里那些块由 marker 从出口注入（见下面的 MARKERS）。
PROSE_NAME = "api_doc_prose.md"
PROSE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), PROSE_NAME)

# ---- 形状（渲染与解析读的是**同一组常量**，所以两处不会各自长成一套）----
API_DOC_TITLE = "# MikuMikuDream Python API"
API_DOC_ENTRIES_HEADING = "## The module"
API_DOC_CODES_HEADING = "### Exit codes"
API_DOC_REFUSALS_HEADING = "### Refusals"
API_DOC_OPERATORS_HEADING = "## Operators"
#: 会话那一面那两节：常规答案里有什么、两种预览各读哪一份。它们从前挂在会话命令那一族底下（那一族
#: 随票 08 整族删掉），今天住在这两个**存活的**组里：随包那三份文本要说的那几句话就在这儿。
API_DOC_READING_HEADING = "## Reading an answer"
#: 那一组底下那两节：一次调用交回来的那份答复的四个键，以及逐算子那一节的 data 行怎么写读。
#: 标题的拼法只有这一处（散文源写同一串字，SKILL 那一张"一句话摘要"表按这两个常量查它）。
API_DOC_ANSWER_HEADING = "### The answer one call hands back"
API_DOC_DATA_HEADING = "### The data line of one operator"
API_DOC_PREVIEWS_HEADING = "## The two previews"
#: 出口那一块的键：随包只有一个内嵌模块，所以出口里只有这一块。
API_DOC_MODULE_KEY = "python_module"
#: 那一块在文档里那一组：每条 entry 的用法介绍住在那一条 entry 所属的那一组底下。
API_DOC_ENTRY_NOTE_GROUPS = ((API_DOC_MODULE_KEY, API_DOC_ENTRIES_HEADING),)
#: 那几个组（= 上面那两对的第二格）：只有这些组底下的小节才是"某一条 entry 的用法介绍"。
API_DOC_MODULE_GROUPS = tuple(group for _key, group in API_DOC_ENTRY_NOTE_GROUPS)
#: 模块那一组底下**不是** entry 用法介绍的那两节（它们说的是整块模块，不是某一条 entry）。
API_DOC_MODULE_OTHER_SECTIONS = (API_DOC_CODES_HEADING, API_DOC_REFUSALS_HEADING)
#: 骨架（五个组，顺序 = 散文源里的顺序 = 渲染出来的那份文档里的顺序）：名字与顺序都钉在这里，
#: "这一份文档有五节、一节不少一节不多、顺序就是这样"这句话才由判据说得出来（散文源给出顺序，
#: 这里的这一份给出"就是这几节"）。判据是 prose_forms.skeleton_problems。
API_DOC_SECTIONS = (API_DOC_ENTRIES_HEADING, API_DOC_READING_HEADING,
                    API_DOC_PREVIEWS_HEADING, API_DOC_OPERATORS_HEADING)
#: 文档里的"组"：一个 `## ` 标题开的那一段，`### ` 那一节属于它上面最近的**一组**。
#: 为什么要按组分：一节的身份是（组，标题，区间）—— 标题字符串本身指认不了一节（同一个名字可以
#: 在两处当标题，`## ` 那一行与它下面某个 `### ` 小节也是两种读法），所以"这一节的那一句摘要取自
#: 出口的哪一块"按组分辨（见 skill_doc.section_summary / _pointer_problems）。
API_DOC_GROUP_PREFIX = "## "
API_DOC_SECTION_PREFIX = "### "
API_DOC_VERSION_PREFIX = "- tool version: "
#: 「可写面」那一行：值只来自出口每一条算子的 writes 那一格（那是声明的一格，不是一张名字
#: 名单）。出口不报它的时候渲染抛并点名那一格 —— 散文源里没有第二份读/做表可以回填。
API_DOC_WRITES_PREFIX = "writes: "
API_DOC_WRITES_KEY = "writes"
#: 「答复里 data 那一格」那一行：值只来自出口每一条算子的 data 那一格（一句用途加一棵字段树）。形状与
#: 可写面那一行同族，只是多了一层嵌套：一个对象写成 {键:类型, ...}，一个列表写成 [类型] / [{键:类型}]
#: （元素是对象时把它的键写出来），可选的那一格写成 键?:类型。这两处拼法（渲染与解析）住在本文件里，
#: 所以"文档里那一行"与"出口那一棵声明"不会各长一套。
API_DOC_DATA_PREFIX = "data: "
API_DOC_DATA_KEY = "data"
API_DOC_DATA_NO_CELL = "(no data cell)"
API_DOC_DATA_SHAPELESS_PREFIX = "(no fixed keys: "
API_DOC_DATA_TWO_KINDS_PREFIX = " (one key is written as two kinds: "
#: 那两句理由的收尾（与字段树的那个壳不是同一个字符：括号套着树，树自己那段是 {..}）。
API_DOC_DATA_REASON_CLOSE = ")"
API_DOC_DATA_OPTIONAL = "?"
API_DOC_DATA_SEPARATOR = ", "
API_DOC_DATA_OBJECT_OPEN = chr(123)
API_DOC_DATA_OBJECT_CLOSE = chr(125)
API_DOC_DATA_LIST_OPEN = "["
API_DOC_DATA_LIST_CLOSE = "]"
API_DOC_DATA_KEY_SEPARATOR = ":"
#: 参数表那五格。**没有**「收不收值」那一列：这一版每一条参数都收一个值（开关型的值是 on / off），
#: 它收什么由类型那一格（text / integer / number / switch / integers / numbers）答 —— 出口里也没有
#: 那一格，恒真的东西不是信息。**取值那一栏紧挨类型那一栏**（两栏一起回答"这个参数
#: 收什么"）：出口声明了闭集就逐个列出（顺序 = 出口的顺序），没声明就写散文源里那一句。渲染器**不替
#: 任何类型推断取值** —— 开关那一类值的拼法是类型那一票的事，不在这里重现。
API_DOC_PARAM_HEADER = "| parameter | required | type | values | help |"
API_DOC_PARAM_RULE = "|---|---|---|---|---|"
#: 取值那一栏里名字之间的分隔符（渲染与判据读的是**同一个**常量：那两处各自写一个的话，
#: "名字与顺序"这条对账就会变成"两处各自拼的一种写法"）。
API_DOC_VALUES_SEPARATOR = ", "
API_DOC_MODULE_HEADER = "| entry | needs the session | what it does |"
API_DOC_MODULE_RULE = "|---|---|---|"
API_DOC_CODE_HEADER = "| code | name | outcome | meaning |"
API_DOC_CODE_RULE = "|---|---|---|---|"
API_DOC_REFUSAL_HEADER = "| exception | raised when | exit code |"
API_DOC_REFUSAL_RULE = "|---|---|---|"
#: 不收参数的那一节写什么：判据按它把一节读成'不收参数'。
API_DOC_NO_PARAMETERS = "(no parameters)"
#: 围栏块那两行定界符（渲染与判据读的是同一对常量：判据按'这一节下第一个围栏块'把示例读出来）。
#: 开头那行带语言标记（'python'），结尾那行只有三个反引号。
API_DOC_CODE_FENCE = "```"
API_DOC_CODE_FENCE_LANG = API_DOC_CODE_FENCE + "python"


# ---- marker：散文源里"这一段由出口渲染"（独占一行，形状与那份控制端口文档同一族）----

#: 两处形状的外壳与读数都住在 prose_forms（三份散文源共用一处实现）：整段 marker（`{{名字}}` 独占
#: 一行）与行内 marker（`{{类:键}}`，见那边的 expand_inline）。这里只把名字接下来用。
MARKER_PREFIX = prose_forms.MARKER_PREFIX
MARKER_SUFFIX = prose_forms.MARKER_SUFFIX
#: 出口里那一格值渲染成一行的那两个名字（那一行的前缀是形状常量，值是出口报的）。
MARKER_VERSION = "version"
MARKER_SCHEMA = "schema"
#: 那几张表与那一族小节：换出的整段由出口渲染（名字不认识 -> 抛并点名，见 MARKERS）。
MARKER_MODULE_ENTRIES = "module_entries"
MARKER_EXIT_CODES = "exit_codes"
MARKER_MODULE_REFUSALS = "module_refusals"
MARKER_OPERATORS = "operators"
MARKERS = (MARKER_VERSION, MARKER_SCHEMA, MARKER_MODULE_ENTRIES, MARKER_EXIT_CODES,
           MARKER_MODULE_REFUSALS, MARKER_OPERATORS)

#: 出口那一格值那一行的前缀（形状常量：出口只报值，不报这一行长什么样）。
API_DOC_SCHEMA_PREFIX = "- machine-readable exit schema: "

# ---- 给别处读的那几句话：形状 <!-- 名字: 那句话 --> ----
#
#   * `skill/<entry 名>`：那一条 entry 那一节在 SKILL 索引里的一句话（一句话跟着它那一节走），
#     它**不进**这份文档；
#   * `values/open`：参数表取值那一栏为空时写的那一句（票 08 把它渲染进表格那一格）。
# 两类话都住在这里，读法各一处：前者见 entry_note_summaries，后者见 open_values_sentence
# （渲染器与判据读的都是 held_sentence，没有第二份写法）。
HELD_PREFIX = "<!--"
HELD_SUFFIX = "-->"
HELD_KEY_SEPARATOR = ": "
HELD_SKILL_PREFIX = "skill/"
HELD_OPEN_VALUES_KEY = "values/open"


def prose_lines():
    """散文源的每一行（**按 splitlines() 归一化**：渲染结果不随检出行尾变）。

    读的是字节再按行拆：CRLF 的检出与 LF 的检出渲染出**同一串**字节，所以这一份不需要仓库根的
    行尾规则（那正是禁止的那条通配）。散文源不在 ⇒ 抛（点名路径）：那说明打包器少了
    一半输入，不能悄悄渲染出一份没有骨架的文档。
    """
    try:
        with io.open(PROSE_PATH, encoding="utf-8", newline="") as handle:
            body = handle.read()
    except OSError as exc:
        raise ValueError("the prose source of the Python API document is not there (%s): %s"
                         % (PROSE_PATH, exc))
    return body.splitlines()


def is_marker(line):
    """这一行是不是**整段**注入那一处的 marker（`{{名字}}` 独占一行；形状住在 prose_forms）。"""
    return prose_forms.is_block_marker(line)


def marker_name(line):
    """整段 marker 那一个名字（{{name}} -> name）。"""
    return prose_forms.block_marker_name(line)


def is_held(line):
    """这一行是不是"这句话是给别处读的、不进这份文档"那一行。"""
    stripped = str(line).strip()
    return stripped.startswith(HELD_PREFIX) and stripped.endswith(HELD_SUFFIX)


def held_key(line):
    """那一行那个名字（`<!-- 名字: ... -->` -> 名字）。"""
    body = str(line).strip()[len(HELD_PREFIX):-len(HELD_SUFFIX)].strip()
    return body.split(HELD_KEY_SEPARATOR, 1)[0].strip()


def held_text(line):
    """那一行那一句话（`<!-- 名字: ... -->` -> ...）。"""
    body = str(line).strip()[len(HELD_PREFIX):-len(HELD_SUFFIX)].strip()
    if HELD_KEY_SEPARATOR not in body:
        return ""
    return body.split(HELD_KEY_SEPARATOR, 1)[1].strip()


def held_lines(prose=None):
    """散文源里那几行"这句话是给别处读的" -> [(名字, 那句话)]（顺序 = 散文源里的顺序）。"""
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    return [(held_key(line), held_text(line)) for line in lines if is_held(line)]


def held_sentence(key, prose=None):
    """散文源里那个名字底下那一句；那个名字不在 -> 抛并点名它（列出它有的那些名字）。"""
    found = held_lines(prose)
    for known, text in found:
        if known == key:
            return text
    raise ValueError("the prose source of the Python API document holds no sentence under %r (it"
                     " holds: %s)" % (key, ", ".join(name for name, _text in found)))


def open_values_sentence(prose=None):
    """参数表取值那一栏为空时写的那一句（渲染器与判据都读它，**只住散文源那一处**）。"""
    return held_sentence(HELD_OPEN_VALUES_KEY, prose)


def declared_values(param):
    """出口给一个参数声明的合法取值 -> [名字]（顺序 = 出口报的顺序；没声明闭集就是空列表）。"""
    return [str(value) for value in ((param or {}).get("values") or [])]


def param_values_cell(param, prose=None):
    """参数表取值那一栏那一格该写着什么。

    出口声明了闭集 ⇒ 逐个列出（顺序 = 出口的顺序）；没声明 ⇒ 散文源里那一句。这一格**不替任何
    类型推断取值**：开关那一类值的拼法是类型那一票的事，渲染器不知道也不猜（见 API_DOC_PARAM_HEADER
    上面那段）。
    """
    values = declared_values(param)
    if values:
        return API_DOC_VALUES_SEPARATOR.join(values)
    return open_values_sentence(prose)


def values_cell_names(cell):
    """取值那一栏那一格里列出的名字（判据那一侧读它；空那一格 -> []）。"""
    text = str(cell or "").strip()
    if not text:
        return []
    return [name.strip() for name in text.split(API_DOC_VALUES_SEPARATOR)]


def entry_note_summaries(prose=None):
    """四条模块入口那一节在 SKILL 索引里的一句话 -> ((那一节的标题, 那一句话), ...)。

    它从**散文源**读（一句话跟着它那一节走）：文档与 SKILL 是同一份渲染的两个产物，两者都指着
    散文源里同一行 —— 于是索引里那一句与文档里那一节不会各自长成一套。
    """
    return tuple((API_DOC_SECTION_PREFIX + name[len(HELD_SKILL_PREFIX):], text)
                 for name, text in held_lines(prose) if name.startswith(HELD_SKILL_PREFIX))


def _cell(text):
    """表格单元：转义竖线与反斜杠、压掉换行（注册表里的 help 里真的有竖线与反斜杠）。

    解析那一步用 _uncell() 走回来，于是渲染与判据共用**这一个**转义 —— 两处各写一份的话，
    "转义规则变了"就会变成"判据读不懂自己渲染的那一份"。
    """
    return (str(text).replace(chr(92) + chr(92), chr(92) * 4).replace("|", chr(92) + "|")
            .replace(chr(13) + chr(10), " ").replace(chr(10), " ").replace(chr(13), " "))


def _uncell(text):
    out = []
    escaped = False
    for character in str(text):
        if escaped:
            out.append(character)
            escaped = False
        elif character == chr(92):
            escaped = True
        else:
            out.append(character)
    return "".join(out)


def _row(cells):
    return "| " + " | ".join(_cell(cell) for cell in cells) + " |"


def _table(header, rule, rows):
    return [header, rule] + [_row(row) for row in rows]


def _module_rows(block):
    """那个模块块（出口里那一块）的入口表那几行：名字 / 要不要会话 / 它做什么。"""
    return [(entry.get("name", ""), "yes" if entry.get("needs_context") else "no",
             entry.get("summary", ""))
            for entry in (block.get("entries") or [])]


def _refusal_rows(module_name, block):
    """一块出口的拒绝表那几行：`<模块名>.<异常名>` / 什么时候抛 / 它带哪个退出码。"""
    return [(module_name + "." + str(row.get("exception", "")), row.get("status", ""),
             str(row.get("exit_code", "")))
            for row in (block.get("refusals") or [])]


def is_visible_operator(entry):
    """这一条算子是不是可见的（那一格是出口自己报的：可见性是声明的一部分）。"""
    return bool((entry or {}).get("visible"))


def is_internal_operator(entry):
    """这一条算子是不是内部的（可见那一格的补集：不另立一份名字名单）。"""
    return not is_visible_operator(entry)


#: 文档那两半的名字（渲染与判据读同一对常量：那一半的身份只有这两个取值）。
OPERATOR_HALF_VISIBLE = "visible"
OPERATOR_HALF_INTERNAL = "internal"
OPERATOR_HALF_KEEP = {OPERATOR_HALF_VISIBLE: is_visible_operator,
                      OPERATOR_HALF_INTERNAL: is_internal_operator}


def operators_where(payload, keep):
    """出口里被 keep 留下的算子（顺序 = 出口的顺序）。

    keep 是唯一的过滤器：两份文档（可见的那一份与内部的那一份）读的都是这一处选择，于是
    "这份文档该有哪几条"只有一份实现，新增一条算子不必改渲染器。
    """
    return [entry for entry in ((payload or {}).get("operators") or []) if keep(entry)]


def visible_operators(payload):
    """出口里"可见"的算子（内部入口不写进那份文档：它们是验收器械，不是用户条目）。"""
    return operators_where(payload, is_visible_operator)


def internal_operators(payload):
    """出口里"内部"的算子（那份内部文档逐条写的就是这一半）。"""
    return operators_where(payload, is_internal_operator)


# ============================ 渲染 ============================

def _marker_lines(payload, name, prose=None, keep=None):
    """一个 marker 换成的那几行（**整段**来自出口；名字不认识 -> 抛并点名它认识的那些）。

    prose 是**这一趟渲染读的那一份**散文源（取值那一栏那句人话住在它里面）：它跟着 doc_lines 那
    一份走，所以"判据拿给定散文渲染"与"渲染器读磁盘上那份"读的是同一串行。
    """
    module = payload.get(API_DOC_MODULE_KEY) or {}
    if name == MARKER_VERSION:
        return [API_DOC_VERSION_PREFIX + str(payload.get("version") or "")]
    if name == MARKER_SCHEMA:
        return [API_DOC_SCHEMA_PREFIX + "%s" % payload.get("schema", "")]
    if name == MARKER_MODULE_ENTRIES:
        return _table(API_DOC_MODULE_HEADER, API_DOC_MODULE_RULE, _module_rows(module))
    if name == MARKER_EXIT_CODES:
        return _table(API_DOC_CODE_HEADER, API_DOC_CODE_RULE,
                      [(row.get("code", ""), row.get("name", ""), row.get("outcomes", ""),
                        row.get("meaning", ""))
                       for row in (payload.get("exit_codes") or [])])
    if name == MARKER_MODULE_REFUSALS:
        return _table(API_DOC_REFUSAL_HEADER, API_DOC_REFUSAL_RULE,
                      _refusal_rows(str(module.get("name") or ""), module))
    if name == MARKER_OPERATORS:
        return _operator_section_lines(payload, prose, keep)
    raise ValueError("the prose source of the Python API document carries the marker %s%s%s, which"
                     " this renderer does not know (it knows: %s)"
                     % (MARKER_PREFIX, name, MARKER_SUFFIX, ", ".join(MARKERS)))


def writes_cell(entry):
    """可写面那一格该写着什么（值只来自出口那条算子的 writes 那一格）。

    出口不报这一格 -> 抛并点名那一条算子与那一格：散文源里没有第二份读/做表可以回填，按名字猜
    更是另一张名单，所以这一格没有第二个来源。四个取值：{} / {view} / {document} / {document,view}（逗号后面不留空格：器械那一行的格子按空白分）。
    """
    name = str((entry or {}).get("name", ""))
    if API_DOC_WRITES_KEY not in (entry or {}):
        raise ValueError("the machine-readable export reports no %s cell for the operator %s: the"
                         " section says which inputs one call may write, and that cell is the"
                         " only source of it (the prose source carries no second table of which operator"
                         " reads and which one acts, and no name list may stand in for it)"
                         % (API_DOC_WRITES_KEY, name))
    return "{%s}" % ",".join(str(part) for part in (entry.get(API_DOC_WRITES_KEY) or []))


def data_cell(entry):
    """答复里 data 那一格那一段该写着什么（值只来自出口那条算子的 data 那一格）。

    出口不报这一格 -> 抛并点名那一条算子与那一格：这一行没有第二个来源。三种写法：

      * 一条字段都没有 -> 这一条答复没有 data 那一格；
      * 出口说这一格的键不是它定的（shapeless：它装的是这一跑打印出来的那个对象）-> 写明这一条理由；
      * 其余 -> 一棵字段树，可选的那一格带一个问号；出口说同名的键有两种取值时，理由跟在后面。

    树与外壳的拼法只有这一处实现：判据把这一行**解析回**同一个形状（parse_data_cell）再与出口逐条比，
    所以"文档里多写了一个键"与"少写了一个键"是两件判得出来的事。
    """
    name = str((entry or {}).get("name", ""))
    if API_DOC_DATA_KEY not in (entry or {}):
        raise ValueError("the machine-readable export reports no %s cell for the operator %s: the section says"
                         " which keys that answer's data cell carries, and that cell is the only source of it"
                         % (API_DOC_DATA_KEY, name))
    cell = entry.get(API_DOC_DATA_KEY) or {}
    shapeless = str(cell.get("shapeless") or "")
    if shapeless:
        return API_DOC_DATA_SHAPELESS_PREFIX + shapeless + API_DOC_DATA_REASON_CLOSE
    fields = cell.get("fields") or []
    if not fields:
        return API_DOC_DATA_NO_CELL
    rendered = _data_fields_text(fields)
    kinds = str(cell.get("one_key_two_kinds") or "")
    return rendered if not kinds else rendered + API_DOC_DATA_TWO_KINDS_PREFIX + kinds + API_DOC_DATA_REASON_CLOSE


def _data_fields_text(fields):
    """一棵字段组成的对象那一格（{键:类型, ...}：对象的键在里面，列表的元素类型在 [] 里）。"""
    written = []
    for field in fields:
        written.append(_data_field_text(field))
    return API_DOC_DATA_OBJECT_OPEN + API_DOC_DATA_SEPARATOR.join(written) + API_DOC_DATA_OBJECT_CLOSE


def _data_field_text(field):
    """一个字段那一格：名字（可选的那个带问号）+ 类型（对象 / 列表把里面的键写出来）。"""
    name = str((field or {}).get("name", ""))
    if (field or {}).get("optional"):
        name += API_DOC_DATA_OPTIONAL
    return name + API_DOC_DATA_KEY_SEPARATOR + _data_type_text(field)


def _data_type_text(field):
    """一个字段的类型那一格（出口报的那一个名字，对象与列表跟着它自己的字段）。"""
    kind = str((field or {}).get("type", ""))
    fields = (field or {}).get("fields") or []
    if kind == "object":
        return _data_fields_text(fields)
    if kind == "list":
        #   元素是对象时把它的键写出来；元素是普通值时列表自己没有键（它装什么写在那条字段的说明里）。
        inner = _data_fields_text(fields) if fields else ""
        return API_DOC_DATA_LIST_OPEN + inner + API_DOC_DATA_LIST_CLOSE
    return kind


def declared_data_paths(cell):
    """出口那一棵字段树展开成**每一条路径** -> {路径: (类型, 是否可选)}（列表的元素在路径里写成 []）。

    这是对账那一侧的读法，与 data_cell() 的写法共用一口径：'a.b' 是对象里那个键，'a[].b' 是列表每个元素
    里那个键。列表本身也是一条路径（它自己就是一个键），所以两个方向都判得出少一个键与多一个键。
    """
    paths = {}

    def walk(fields, prefix):
        for field in fields or []:
            name = str((field or {}).get("name", ""))
            path = name if not prefix else prefix + "." + name
            paths[path] = (str(field.get("type", "")), bool(field.get("optional")))
            walk(field.get("fields") or [], path + "[]" if str(field.get("type", "")) == "list" else path)

    walk(((cell or {}).get("fields") or []), "")
    return paths


class _DataTreeReader:
    """那一行那棵树的一个读者（一个字符一个字符往前走，读不出来就抛并点名读到哪儿了）。"""

    def __init__(self, text):
        self.text = text
        self.at = 0

    def read(self):
        paths = {}
        self._walk(paths, "")
        if self.at != len(self.text):
            raise ValueError("the data cell line reads as a tree of keys and carries more after it: %r"
                             % self.text[self.at:])
        return paths

    def _walk(self, paths, prefix):
        self._expect(API_DOC_DATA_OBJECT_OPEN)
        if self._peek() == API_DOC_DATA_OBJECT_CLOSE:
            self.at += 1
            return
        while True:
            name = self._name()
            optional = name.endswith(API_DOC_DATA_OPTIONAL)
            if optional:
                name = name[:-1]
            self._expect(API_DOC_DATA_KEY_SEPARATOR)
            path = name if not prefix else prefix + "." + name
            if self._peek() == API_DOC_DATA_OBJECT_OPEN:
                paths[path] = ("object", optional)
                self._walk(paths, path)
            elif self._peek() == API_DOC_DATA_LIST_OPEN:
                paths[path] = ("list", optional)
                self.at += 1
                if self._peek() == API_DOC_DATA_LIST_CLOSE:
                    self.at += 1
                else:
                    self._walk(paths, path + "[]")
                    self._expect(API_DOC_DATA_LIST_CLOSE)
            else:
                paths[path] = (self._name(), optional)
            if self._peek() == API_DOC_DATA_SEPARATOR.strip():
                self.at += 1
                self._expect(" ")
                continue
            self._expect(API_DOC_DATA_OBJECT_CLOSE)
            return

    def _name(self):
        start = self.at
        while self.at < len(self.text) and self.text[self.at] not in (
                API_DOC_DATA_KEY_SEPARATOR, API_DOC_DATA_SEPARATOR.strip(), API_DOC_DATA_OBJECT_CLOSE,
                API_DOC_DATA_LIST_OPEN):
            self.at += 1
        if self.at == start:
            raise ValueError("the data cell line carries no name at %d" % start)
        return self.text[start:self.at]

    def _peek(self):
        return self.text[self.at:self.at + 1]

    def _expect(self, character):
        if self._peek() != character:
            raise ValueError("the data cell line does not read at %d: expected %r, found %r"
                             % (self.at, character, self._peek()))
        self.at += 1


def parse_data_cell(text):
    """那一行（渲染出来的那一段）解析回结构 -> (路径 -> (类型, 是否可选), 两句理由)。

    读法与 data_cell() 的写法共用上面那组常量：'这里写着别的名字'与'这里写着一个出口没报的键'于是都是
    判得出来的事（见 data_cell_problems）。这一读取是判据那一侧的实现，渲染器不读它。
    """
    written = str(text or "")
    if written == API_DOC_DATA_NO_CELL:
        return {}, {"shapeless": "", "one_key_two_kinds": ""}
    if written.startswith(API_DOC_DATA_SHAPELESS_PREFIX) and written.endswith(API_DOC_DATA_REASON_CLOSE):
        reason = written[len(API_DOC_DATA_SHAPELESS_PREFIX):-1]
        return {}, {"shapeless": reason, "one_key_two_kinds": ""}
    kinds = ""
    tree = written
    at = written.find(API_DOC_DATA_TWO_KINDS_PREFIX)
    if at >= 0:
        tree = written[:at]
        kinds = written[at + len(API_DOC_DATA_TWO_KINDS_PREFIX):]
        if kinds.endswith(API_DOC_DATA_REASON_CLOSE):
            kinds = kinds[:-1]
    paths = _DataTreeReader(tree).read()
    return paths, {"shapeless": "", "one_key_two_kinds": kinds}


def data_cell_problems(name, cell, text):
    """那一条算子的 data 那一行与出口那一棵声明**双向**对账 -> [点名的行]（空 = 一致）。

    每条都点名是哪个算子与哪一条路径：出口声明了而文档没渲（data-drift）、文档渲了而出口没报
    （data-extra）、同一条路径上类型或可选性不同（data-drift）、以及那两句理由（shapeless 与
    one_key_two_kinds）两端不一致。路径比到每一层：'a.b' 与 'a[].b' 各是各的一条。
    """
    claimed = cell or {}
    try:
        got_paths, read = parse_data_cell(text)
    except ValueError as exc:
        return ["data-drift: %s carries a %s line this reader cannot read (%s): %r"
                % (name, API_DOC_DATA_KEY, exc, text)]
    problems = []
    for reason in ("shapeless", "one_key_two_kinds"):
        want = str(claimed.get(reason) or "")
        got = read.get(reason, "")
        if want == got:
            continue
        if want:
            problems.append("data-drift: %s is documented with the %s reason %r, expected %r"
                            % (name, reason, got, want))
        else:
            problems.append("data-extra: %s is documented with the %s reason %r, and this exit says none"
                            % (name, reason, got))
    want_paths = declared_data_paths(claimed)
    for path in sorted(want_paths):
        if path not in got_paths:
            problems.append("data-drift: %s does not render the data cell key %r, expected it in the %r line"
                            % (name, path, API_DOC_DATA_PREFIX))
            continue
        if got_paths[path] != want_paths[path]:
            problems.append("data-drift: %s renders the data cell key %r as %r, expected %r (type, optional)"
                            % (name, path, got_paths[path], want_paths[path]))
    for path in sorted(set(got_paths) - set(want_paths)):
        problems.append("data-extra: %s renders the data cell key %r, which this exit does not declare"
                        % (name, path))
    return problems


def data_cell_problems_of(entry, cell_text):
    """一条算子那一行与出口那一格（判据与反证读的都是这一处）。"""
    return data_cell_problems(str((entry or {}).get("name", "")),
                              (entry or {}).get(API_DOC_DATA_KEY) or {}, cell_text)


def _operator_section_lines(payload, prose=None, keep=None):
    """逐算子那几节：一节一个标题 + 出口那一句摘要 + 参数表 + 是读还是做。

    整段由出口渲染（顺序 = 出口报出来的算子顺序，keep 选那一半：可见的那一半或内部的那一半），
    那一节的标题也是出口里的名字。参数表那五格里有四格来自出口（values 那一格对没声明闭集的参数是
    散文源里那一句，见 param_values_cell），最后那行读 writes 那一格（见 writes_cell）。
    """
    out = []
    for entry in operators_where(payload, keep or is_visible_operator):
        out.append("")
        out.append(API_DOC_SECTION_PREFIX + str(entry.get("name", "")))
        out.append("")
        out.append(str(entry.get("summary", "")))
        out.append("")
        params = entry.get("params") or []
        if params:
            #   类型那一列照抄出口那一格（param_type_name() 的写法），渲染侧一个类型名字都不写：
            #   它是**声明**的一部分，出处只有出口那一处。取值那一列也是：闭集那几个名字照抄出口
            #   报的顺序，没声明闭集就写散文源里那一句 —— 渲染侧一个取值名字都不写。
            out += _table(API_DOC_PARAM_HEADER, API_DOC_PARAM_RULE,
                          [("--%s" % param.get("name", ""),
                            "yes" if param.get("required") else "no",
                            str(param.get("type", "")),
                            param_values_cell(param, prose),
                            param.get("help", ""))
                           for param in params])
        else:
            out.append(API_DOC_NO_PARAMETERS)
        out.append("")
        out.append(API_DOC_WRITES_PREFIX + writes_cell(entry))
        #   答复里 data 那一格：形状与上面那一行同族，值同样只来自出口（见 data_cell）。
        out.append(API_DOC_DATA_PREFIX + data_cell(entry))
    return out


def _expand(payload, lines, prose, keep=None):
    """散文源那几行 -> 文档那几行：marker 换成出口渲染的那一段，给别处读的那几行不进文档。

    lines 与 prose 是**同一串行**：lines 是这一次要展开的那一段，prose 是整份散文源（取值那一栏那句
    人话按它读）。
    """
    out = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if is_held(line):
            index += 1
            continue
        if not is_marker(line):
            #   行内那一处注入（`{{类:键}}`）是这一行里唯一会被换掉的东西（名字与数字都回填出口
            #   自己报的那一个），整段 marker 上面那一支已经处理完了（见 prose_forms.expand_inline）。
            out.append(package_names.fill_names(prose_forms.expand_inline(payload, line)))
            index += 1
            continue
        out += _marker_lines(payload, marker_name(line), prose, keep)
        index += 1
    return out


def doc_lines(payload, prose=None, keep=None):
    """整份文档的每一行：散文源那一条骨架 + 每个 marker 换成的那一段（顺序 = 散文源的顺序）。

    prose 给定则用给定那一份（判据的反证用它，不必去改磁盘上的散文源）；不给则读散文源那一个文件。
    keep 是逐算子那一半的过滤器（缺省 = 可见的那一半）：两份文档只在这一个参数上不同。
    """
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    out = _expand(payload, lines, lines, keep)
    while out and out[-1] == "":
        out.pop()
    return out


def api_doc_text(payload, prose=None, keep=None):
    """整份文档的文本（恒为 LF，末尾一个换行）。keep 同 doc_lines。"""
    return chr(10).join(doc_lines(payload, prose, keep)) + chr(10)


TABLE_HEADERS = (API_DOC_PARAM_HEADER, API_DOC_PARAM_RULE, API_DOC_MODULE_HEADER,
                 API_DOC_MODULE_RULE, API_DOC_CODE_HEADER, API_DOC_CODE_RULE,
                 API_DOC_REFUSAL_HEADER, API_DOC_REFUSAL_RULE)



def _split_row(line):
    """一行表格切成单元：**带转义的那种竖线不算分隔符**（_cell 把竖线写成反斜杠+竖线）。"""
    cells = []
    current = []
    escaped = False
    for character in line.strip().strip('|'):
        if escaped:
            current.append(character)
            escaped = False
        elif character == chr(92):
            escaped = True
            current.append(character)
        elif character == '|':
            cells.append(''.join(current))
            current = []
        else:
            current.append(character)
    cells.append(''.join(current))
    return [cell.strip() for cell in cells]


def _is_rule_row(cells):
    """这一行是不是表格的分隔行（每一格只有横线）。

    为什么除字面量之外还按**形状**认一次：判据的反证会把某一栏从表里删掉（表头与分隔行跟着少一格），
    那时分隔行不再是渲染器写的那一串 —— 认不出它，它就会被读成一条数据行（"--" 开头），判词里于是
    多出一堆读表头读出来的噪声。
    """
    return bool(cells) and all(cell and set(cell) <= {"-"} for cell in cells)


def _rows_of(lines):
    """几行里属于表格的数据行（跳过表头与分隔行；单元已经反转义）。"""
    rows = []
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("|") or stripped in TABLE_HEADERS:
            continue
        cells = _split_row(stripped)
        if _is_rule_row(cells):
            continue
        rows.append([_uncell(cell) for cell in cells])
    return rows


def _table_after(text, heading):
    """某一节标题之后的那张表的数据行 -> 列表；那一节没有表 -> None。"""
    lines = text.splitlines()
    try:
        start = lines.index(heading)
    except ValueError:
        return None
    rows = []
    for line in lines[start + 1:]:
        stripped = line.strip()
        if stripped.startswith("## "):
            break
        rows.extend(_rows_of([line]))
    return rows


def _group_lines(text, heading):
    """heading 那一节到**下一个 `## ` 标题之前**的那几行；heading 不在 -> None。

    组这一层是必需的：一节的身份是（组，标题，区间）—— 单按标题那一行找一节，同名标题出现两次时
    两节会被读成一节（判据也就看不出'这一节取错了'）。
    """
    lines = text.splitlines()
    if heading not in lines:
        return None
    out = []
    for line in lines[lines.index(heading) + 1:]:
        if line.startswith(API_DOC_GROUP_PREFIX):
            break
        out.append(line)
    return out


def _fenced_examples(block):
    """一段（一族的那几行）里**每一个**围栏块的内容（行序原样，围栏那两行不算）；没有 -> []。

    一段里可以不止一个围栏块，所以"取第几个"单独写成一层（_fenced_example），
    几个读法共用这一份扫描。
    """
    blocks = []
    current = None
    for line in block:
        stripped = line.strip()
        if current is None:
            if stripped.startswith(API_DOC_CODE_FENCE):
                current = []
            continue
        if stripped == API_DOC_CODE_FENCE:
            blocks.append(current)
            current = None
            continue
        current.append(line)
    return blocks


def _fenced_example(block):
    """一段里**第一个**围栏块的内容（行序原样，围栏那两行不算）；没有 -> None。"""
    blocks = _fenced_examples(block)
    return blocks[0] if blocks else None


def api_doc_module_example(text):
    """`## The module` 那一节里**第一个**围栏块的内容（行序原样，围栏那两行不算）；没有 -> None。

    那条判据把这里读出来的每一行**原样**喂给包装程序的 `py`（不拼、不接、不改一个字），
    所以文档里那段示例就是被判据跑过的那段：这一份只负责读，跑得通跑不通由那一次真跑说了算。
    """
    block = _group_lines(text, API_DOC_ENTRIES_HEADING)
    return None if block is None else _fenced_example(block)


def api_doc_sections(text):
    """文档解析回结构：{算子名: {"summary", "writes", "params"}}。

    这是**判据那一侧**的读法，与 _operator_section_lines() 的写法共用上面那组常量。params 里每个
    参数是那三格（required / type / **取值那一栏的原文**）—— "这一格少了"与"这一格写着别的名字"
    不是同一件事，所以取值那一栏整格留原文：判据按 param_values_cell 算出来的那一格与它逐字比。
    """
    sections = {}
    state = {"name": None, "block": []}

    def flush():
        name = state["name"]
        if name is None:
            return
        summary, writes, data, params = "", "", None, {}
        for line in state["block"]:
            if line.startswith(API_DOC_WRITES_PREFIX):
                writes = line[len(API_DOC_WRITES_PREFIX):].strip()
            elif line.startswith(API_DOC_DATA_PREFIX):
                data = line[len(API_DOC_DATA_PREFIX):].strip()
            elif line.strip().startswith("|"):
                continue
            elif line.strip() and not summary:
                summary = line.strip()
        for cells in _rows_of(state["block"]):
            if len(cells) >= 4 and cells[0].startswith("--"):
                #   那一行少了取值那一栏（四格而不是五格）= 那一格读成空串，"这一栏不在"于是被
                #   判成"它写着一格空的"，点名到算子与参数（反证：把那一栏从文档里删掉）。
                params[cells[0][2:]] = (cells[1], cells[2], cells[3] if len(cells) >= 5 else "")
        sections[name] = {"summary": summary, "writes": writes, "data": data, "params": params}

    in_operators = False
    for line in text.splitlines():
        if not in_operators:
            if line == API_DOC_OPERATORS_HEADING:
                in_operators = True
            continue
        if line.startswith(API_DOC_SECTION_PREFIX):
            flush()
            state = {"name": line[len(API_DOC_SECTION_PREFIX):].strip(), "block": []}
            continue
        if state["name"] is not None:
            state["block"].append(line)
    flush()
    return sections


def _prose_problems(prose, payload):
    """散文源那一半的四条（骨架 / 数字 / 表格 / 名字）-> [点名的行]（空 = 一致）。

    四条只许有一处实现，所以它们住在 prose_forms，三个渲染器读的都是那一份；这里只把这一份散文源
    与这一个出口接上去。骨架那一份钉在 API_DOC_SECTIONS（文档有哪几节是文档的形状，顺序由散文源给）。
    """
    problems = prose_forms.skeleton_problems(API_DOC_SECTIONS, prose, "api-doc")
    problems += prose_forms.prose_fence_problems(prose, "api-doc")
    problems += prose_forms.prose_number_problems(prose, "api-doc")
    problems += prose_forms.prose_table_problems(prose, "api-doc", TABLE_HEADERS)
    problems += prose_forms.prose_name_problems(prose, payload, "api-doc")
    #   注入那一半：散文里每一个行内 marker 的键都得在出口里找得到（见 prose_forms.inline_problems）。
    problems += prose_forms.inline_problems(prose, payload, "api-doc")
    return problems


def version_problems(payload, text):
    """版本字面量恰好一处（= 出口报的那一个）-> [点名的行]。两份文档读同一处实现。"""
    version = str(payload.get("version") or "")
    if not version:
        return ["version-missing: the exit reports no version, so the document cannot carry one"]
    found = text.count(version)
    if found == 1:
        return []
    return ["version-literal: the document carries the tool version %r %d times, expected exactly 1"
            " (the only one is the one the exit reports)" % (version, found)]


def _module_problems(payload, text):
    module = payload.get(API_DOC_MODULE_KEY) or {}
    name = str(module.get("name") or "")
    problems = []
    rows = _table_after(text, API_DOC_ENTRIES_HEADING) or []
    for entry in (module.get("entries") or []):
        want = str(entry.get("name", ""))
        seen = [row for row in rows if row and row[0] == want]
        if not seen:
            problems.append("entry-missing: the document does not document the module entry %s,"
                             " expected one row in %r" % (want, API_DOC_MODULE_HEADER))
            continue
        row = seen[0]
        want_session = "yes" if entry.get("needs_context") else "no"
        got_session = row[1] if len(row) > 1 else ""
        if got_session != want_session:
            problems.append("entry-session: %s is documented as needing the session %r,"
                             " expected %r" % (want, got_session, want_session))
    rows = _table_after(text, API_DOC_REFUSALS_HEADING) or []
    for refusal in (module.get("refusals") or []):
        want = name + "." + str(refusal.get("exception", ""))
        seen = [row for row in rows if row and row[0] == want]
        if not seen:
            problems.append("refusal-missing: the document does not document the refusal %s,"
                             " expected one row in %r" % (want, API_DOC_REFUSAL_HEADER))
            continue
        row = seen[0]
        got = (row[1] if len(row) > 1 else "", row[2] if len(row) > 2 else "")
        expected = (str(refusal.get("status", "")), str(refusal.get("exit_code", "")))
        if got != expected:
            problems.append("refusal-semantics: %s is documented as (raised when, exit code) = %r,"
                             " expected %r" % (want, got, expected))
    rows = _table_after(text, API_DOC_CODES_HEADING) or []
    for entry in (payload.get("exit_codes") or []):
        want = str(entry.get("code", ""))
        seen = [row for row in rows if row and row[0] == want]
        if not seen:
            problems.append("exit-code-missing: the document has no row for exit code %s" % want)
            continue
        row = seen[0]
        got = (row[1] if len(row) > 1 else "", row[2] if len(row) > 2 else "",
               row[3] if len(row) > 3 else "")
        expected = (str(entry.get("name", "")), str(entry.get("outcomes", "")),
                    str(entry.get("meaning", "")))
        if got != expected:
            problems.append("exit-code-meaning: exit code %s is documented as (name, outcome, meaning)"
                             " = %r, expected %r" % (want, got, expected))
    return problems


def api_doc_entry_sections(text):
    """文档里每条 entry 的用法介绍那一节 -> {entry 名: {"group", "prose", "example"}}。

    这是**判据那一侧**的读法，与 _entry_note_lines() 的写法共用上面那组常量。一节的身份按**组**认：
    一个模块组底下的 `### ` 小节里，除了 `### Exit codes` 与 `### Refusals` 那两节（它们说的是整块
    模块），其余每一条都是某一条 entry 的用法介绍 —— 名字本身指认不了一节（算子那一组底下也有
    `### <名字>` 那样的小节，它们不算数）。example 是那一节里**第一个**围栏块的内容，没有就是 None。
    """
    sections = {}
    group = ""
    heading = None
    block = []

    def flush():
        if heading is None:
            return
        blocks = _fenced_examples(block)
        prose = []
        inside = False
        for line in block:
            stripped = line.strip()
            if not inside and stripped.startswith(API_DOC_CODE_FENCE):
                inside = True
                continue
            if inside and stripped == API_DOC_CODE_FENCE:
                inside = False
                continue
            if not inside and stripped:
                prose.append(stripped)
        sections[heading] = {
            "group": group,
            "prose": " ".join(prose),
            "example": blocks[0] if blocks else None}

    for line in text.splitlines():
        if line.startswith(API_DOC_GROUP_PREFIX):
            flush()
            group = line.strip()
            heading, block = None, []
            continue
        if line.startswith(API_DOC_SECTION_PREFIX):
            flush()
            name = line[len(API_DOC_SECTION_PREFIX):].strip()
            heading = (name if group in API_DOC_MODULE_GROUPS
                       and line.strip() not in API_DOC_MODULE_OTHER_SECTIONS else None)
            block = []
            continue
        if heading is not None:
            block.append(line)
    flush()
    return sections


def prose_entry_notes(prose=None):
    """散文源里"某一条 entry 的用法介绍"那些名字 -> [(组, 名字)]（顺序 = 散文源里的顺序）。

    一节的身份是（组，标题）：散文源里 `### <名字>` 那一节是那一条 entry 的介绍，行里的
    `<!-- skill/<名字>: ... -->` 是它的索引那一句 —— 两者都挂在它上面最近的那个 `## ` 组底下
    （那正是"一句话跟着它那一节走"这句话可判的地方）。这是**判据那一侧**的读法：渲染器那张
    "哪条 entry 有介绍"的表搬进散文源之后，那张表就是散文源，所以"表里还留着一条出口不报的
    entry"按它判（见 _entry_note_problems 的 entry-note-stale）。
    """
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    found = []
    group = ""
    for line in lines:
        if line.startswith(API_DOC_GROUP_PREFIX):
            group = line.strip()
            continue
        if line.startswith(API_DOC_SECTION_PREFIX):
            #   `### Exit codes` 与 `### Refusals` 说的是整块模块，不是某一条 entry 的介绍。
            if line.strip() in API_DOC_MODULE_OTHER_SECTIONS:
                continue
            found.append((group, line.strip()[len(API_DOC_SECTION_PREFIX):].strip()))
            continue
        if is_held(line):
            key = held_key(line)
            if key.startswith(HELD_SKILL_PREFIX):
                found.append((group, key[len(HELD_SKILL_PREFIX):]))
    return found


def _entry_note_problems(payload, text, prose=None):
    """每条 entry 与它那一节用法介绍**双向**对账 -> [点名的行]（空 = 一致）。

    三个方向都判：出口报的每条 entry 在它那一组底下必须有一节（正文 + 一段示例）；文档里多出来的
    那几节（出口没报的名字）必须红；那一条 entry 的介绍出口也得报过（否则那一行是旧的 —— 今天那张
    表就是散文源，见 prose_entry_notes）。prose 给定则判给定那一份（反证用它）。
    """
    sections = api_doc_entry_sections(text)
    notes = prose_entry_notes(prose)
    wanted = {}
    problems = []
    for key, group in API_DOC_ENTRY_NOTE_GROUPS:
        block = payload.get(key) if isinstance(payload, dict) else None
        if not isinstance(block, dict):
            continue
        entries = [str(entry.get("name", "")) for entry in (block.get("entries") or [])]
        for name in entries:
            wanted[name] = group
        for name in sorted(set(entry for known_group, entry in notes if known_group == group)
                           - set(entries)):
            problems.append("entry-note-stale: the prose source holds an introduction for %r and the"
                            " module block %r of this exit does not report that entry"
                            % (name, key))
    for name in sorted(wanted):
        if name not in sections:
            problems.append("entry-note-missing: the document has no introduction for the module entry"
                            " %s (this exit reports it, so it takes one %s%s section under %r)"
                            % (name, API_DOC_SECTION_PREFIX, name, wanted[name]))
            continue
        section = sections[name]
        if section["group"] != wanted[name]:
            problems.append("entry-note-group: the introduction of the entry %s sits under %r, expected"
                            " it under %r" % (name, section["group"], wanted[name]))
        if not section["prose"]:
            problems.append("entry-note-prose: the introduction of the entry %s carries no prose (a"
                            " heading and an example do not say how it is called)" % name)
        if section["example"] is None:
            problems.append("entry-note-example: the introduction of the entry %s carries no fenced"
                            " example (each of them shows a call that really runs)" % name)
    for name in sorted(set(sections) - set(wanted)):
        problems.append("entry-note-extra: the document introduces the entry %s and no module block of"
                        " this exit reports that name" % name)
    return problems


def _param_values_problems(op_name, param_name, declared, expected, cell):
    """参数表取值那一栏那一格与出口声明的取值**双向**对账 -> [点名的行]（空 = 一致）。

    两个方向都判，两条都点名叫得出是**哪个算子的哪个参数**，且期望与实际都打出来：

      * 出口声明了闭集而那一栏与它不一致（少一个名字 / 换一个名字 / 顺序不同 / 那一栏整个不在）
        ⇒ param-values-drift；
      * 那一栏列了出口没报的名字（闭集里没有的、或出口整个没声明闭集）⇒ param-values-extra。

    declared 是出口声明的那一串名字（空 = 出口没声明闭集）；expected 是那一格该写着的原文
    （param_values_cell 算出来的：闭集逐个列出，否则散文源里那一句）；cell 是文档那一格的原文。
    """
    got = str(cell or "")
    expected = str(expected)
    if got == expected:
        return []
    problems = ["param-values-drift: %s --%s is documented with the values %r, expected %r (that cell"
                " holds the values this exit declares, in the order it declares them)"
                % (op_name, param_name, got, expected)]
    extra = [item for item in values_cell_names(got) if item not in declared]
    if extra:
        problems.append("param-values-extra: %s --%s is documented with %s, which this exit does not report"
                        " among the values of that parameter (%r)"
                        % (op_name, param_name, ", ".join(repr(item) for item in extra), declared))
    return problems


def operator_problems(payload, text, prose=None, keep=None, half=OPERATOR_HALF_VISIBLE):
    """文档里逐算子那几节 == 出口的那一半（keep 选那一半，half 只是判词里的那个名字）。

    两份文档读的是这一个函数：可见的那一份传缺省（可见那一半），内部的那一份传
    keep=is_internal_operator 与 half=internal。两个方向都判，每条都点名是哪一条算子。
    """
    sections = api_doc_sections(text)
    wanted = {}
    for entry in operators_where(payload, keep or is_visible_operator):
        wanted[str(entry.get("name", ""))] = entry
    problems = []
    for name in sorted(wanted):
        entry = wanted[name]
        if name not in sections:
            problems.append("operator-missing: the document has no section for the operator %s, but"
                             " the exit reports it as %s (expected one %r heading)"
                             % (name, half, API_DOC_SECTION_PREFIX))
            continue
        section = sections[name]
        if section["summary"] != str(entry.get("summary", "")):
            problems.append("summary-drift: %s is documented with a different one-sentence summary"
                             " (%r)" % (name, section["summary"][:60]))
        #   只读那一格：出口那一格不在 -> 点名那一格（这一行没有别的来源）；在 -> 双向对账。
        if API_DOC_WRITES_KEY not in entry:
            problems.append("writes-cell-missing: the exit reports no %s cell for the operator %s"
                             " (that line has no source without it)"
                             % (API_DOC_WRITES_KEY, name))
        elif section["writes"] != writes_cell(entry):
            problems.append("writes-drift: %s is documented with the writes cell %r, expected %r"
                             " (that line holds the cell this exit declares for the operator)"
                             % (name, section["writes"], writes_cell(entry)))
        #   同一个方向读 data 那一格：出口那一格不在 -> 点名那一格；在 -> 两个方向逐条路径对账。
        if API_DOC_DATA_KEY not in entry:
            problems.append("data-cell-missing: the exit reports no %s cell for the operator %s"
                            " (that line has no source without it)" % (API_DOC_DATA_KEY, name))
        elif section["data"] is None:
            problems.append("data-cell-missing: %s carries no %s line, and this exit declares a data cell for"
                            " that operator" % (name, API_DOC_DATA_PREFIX.strip()))
        else:
            problems += data_cell_problems_of(entry, section["data"])
        want_params = {}
        want_values = {}
        want_declared = {}
        for param in (entry.get("params") or []):
            key = str(param.get("name", ""))
            want_params[key] = ("yes" if param.get("required") else "no", str(param.get("type", "")))
            want_values[key] = param_values_cell(param, prose)
            want_declared[key] = declared_values(param)
        for param in sorted(set(want_params) - set(section["params"])):
            problems.append("param-missing: %s does not document the parameter --%s, expected it in"
                             " its parameter table" % (name, param))
        for param in sorted(set(section["params"]) - set(want_params)):
            problems.append("param-extra: %s documents the parameter --%s, which the exit does not"
                             " declare" % (name, param))
        for param in sorted(set(want_params) & set(section["params"])):
            got = section["params"][param]
            if got[:2] != want_params[param]:
                problems.append("param-drift: %s --%s is documented as (required, type) = %r,"
                                 " expected %r" % (name, param, got[:2], want_params[param]))
            problems += _param_values_problems(name, param, want_declared[param],
                                               want_values[param], got[2])
    for name in sorted(set(sections) - set(wanted)):
        problems.append("operator-extra: the document has a section for %s, which the exit does not"
                         " report as a %s operator" % (name, half))
    return problems


def other_half_section_problems(payload, text, half):
    """这一份文档里另一半算子的节一个都不许有 -> [点名的行]（空 = 一个都没有）。

    两向同一处实现：那份可见的文档里不许出现内部算子的节，那份内部文档里也不许出现可见算子的节
    （两份文档各只写自己那一半）。判的是名字出现的地方里唯一由渲染器放名字的那一处：小节标题。
    """
    other = OPERATOR_HALF_INTERNAL if half == OPERATOR_HALF_VISIBLE else OPERATOR_HALF_VISIBLE
    lines = [line.strip() for line in str(text).splitlines()]
    problems = []
    for entry in operators_where(payload, OPERATOR_HALF_KEEP[other]):
        name = str(entry.get("name", ""))
        if name and (API_DOC_SECTION_PREFIX + name) in lines:
            problems.append("other-half-section: the document carries the %s half and it has a section"
                             " for the operator %s, which this exit reports as %s" % (half, name, other))
    return problems


#: 票 08 删掉的那一组：出口顶层那把键与那份文档里那一节。判据按这两个名字判**缺席**
#: （把那一块塞回出口 / 把那一组塞回文档都必须红并点名，见 _deleted_group_problems）。
DELETED_EXIT_KEY = "session"
DELETED_DOC_GROUP = "## Session commands"


def _deleted_group_problems(payload, text):
    """票 08 删掉的那一组**不许回来**。-> [点名的行]（空 = 不在）。

    这一条是**消极**判词：今天没有与之对应的正主张（渲染器不再渲染那一组、出口也不再报它）。
    它不是空转 —— 那把键**不参与渲染**，"某一份出口又带上了它、渲染出来的字节却一字节不差"
    这件事逐字节比对看不见，本函数判的就是它。
    """
    problems = []
    keys = set(payload) if isinstance(payload, dict) else set()
    if DELETED_EXIT_KEY in keys:
        problems.append("session-block: the exit reports a top-level %r block, and this document has no"
                        " section for it" % DELETED_EXIT_KEY)
    marker = '"' + DELETED_EXIT_KEY + '":'
    if marker in text:
        problems.append("session-line: the document carries a %r line" % marker)
    if DELETED_DOC_GROUP in text:
        problems.append("session-section: the document carries the %r group" % DELETED_DOC_GROUP)
    return problems


def api_doc_problems(payload, text, prose=None):
    """文档 == 那个出口（外加散文源那一侧"这一条 entry 的介绍还在不在"那一条）。

    -> [点名的行]（空 = 一致；每条都说清判了什么 / 期望 / 实际）。

    双向：出口有的可见算子文档里必须有（且**逐参数**对得上），文档有的算子出口里也必须有；
    出口报的那一块模块与它自己那一节双向对账（随包只有一个内嵌模块，所以只有一块）；
    **参数表取值那一栏**另有一条双向对账（见 _param_values_problems）：出口声明了闭集而那一栏与它
    不一致（少一个名字 / 换一个名字 / 顺序不同 / 那一栏整个不在）要红，那一栏列了出口没报的名字也要
    红，两条都点名是哪个算子的哪个参数；
    另加一条消极判词：票 08 删掉的那一组（出口顶层那把键 / 文档里那一节）不许回来；
    内部算子的节一个都不许出现在这里（那份文档写的是内部那一半，见 other_half_section_problems）。

    prose 给定则散文源那一侧判给定那一份（反证用它，不必去改磁盘上那份散文源）；不给则读
    tools/api_doc_prose.md 那一个文件 —— 与 control_port_doc 那个口子同形。
    """
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    problems = _prose_problems(lines, payload)
    problems += version_problems(payload, text)
    problems += _module_problems(payload, text)
    problems += _entry_note_problems(payload, text, lines)
    problems += operator_problems(payload, text, lines)
    problems += other_half_section_problems(payload, text, OPERATOR_HALF_VISIBLE)
    problems += _deleted_group_problems(payload, text)
    return problems


if __name__ == "__main__":
    import io
    import json
    import sys

    payload = json.load(io.open(sys.argv[1], encoding="utf-8"))
    sys.stdout.write(api_doc_text(payload))
