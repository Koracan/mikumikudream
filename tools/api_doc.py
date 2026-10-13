#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内那份 Python API 文档：**渲染**与**判据**用的同一个形状（一份实现）。

它整份内容只来自两处：`--api-json` 报的那份 JSON（本文件的 api_doc_text(payload)），以及下面
写死的英文句子。**打包那一趟读的是窗口那个程序**的那一份（`MikuMikuDream.exe --api-json`）：它是
两块模块（算子层与界面层）的**超集**，所以"这一版有哪几层"这句话在文档里写得全 —— 命令行那一份里
界面层那一块整个缺席。**没有生成时间、没有绝对路径、版本字面量只有一处**（= 出口报的那个），
所以同一次构建渲染两次逐字节相同，它才能进便携包而不让包变得不可复现。

为什么"渲染"与"判据"必须共用这一份：文档是从出口渲染的，所以"加一个算子忘了写文档"这件事
只可能以**另一种**方式发生（判据读的是另一套解析）。两套形状各写一份的话，"文档漏了一个算子"
永远判不出来 —— 于是这里给出 api_doc_problems(payload, text)：它把文档解析回结构，与出口
**双向**对账（少一节 / 多一节 / 少一个参数 / 少一个必需标记都点名是哪一条）。

用法：

    text = api_doc_text(payload)               # 打包时写进暂存目录
    problems = api_doc_problems(payload, text) # 判据（空列表 = 一致）
"""

#: 包内路径：与 README 同层的一个目录（docs/）。
API_DOC_DIR = "docs"
API_DOC_NAME = "PYTHON-API.md"
API_DOC_PATH = "%s/%s" % (API_DOC_DIR, API_DOC_NAME)

#: 生成器键（打包脚本按它认"这一份是渲染出来的"；repo:<路径> 那一族是按字节搬）。
GENERATED_API_JSON_DOC = "api-json"

# ---- 形状（渲染与解析读的是**同一组常量**，所以两处不会各自长成一套）----
API_DOC_TITLE = "# MikuMikuDream Python API"
API_DOC_ENTRIES_HEADING = "## The module"
API_DOC_CODES_HEADING = "### Exit codes"
API_DOC_REFUSALS_HEADING = "### Refusals"
API_DOC_OPERATORS_HEADING = "## Operators"
#: 会话那一面那两节：常规答案里有什么、两种预览各读哪一份。它们从前挂在会话命令那一族底下（那一族
#: 随票 08 整族删掉），今天住在这两个**存活的**组里：随包那三份文本要说的那几句话就在这儿。
API_DOC_READING_HEADING = "## Reading an answer"
API_DOC_PREVIEWS_HEADING = "## The two previews"
#: 界面层那一层的出口那一节：出口**真的报了**那一块（`python_module_gui`）时才渲染 —— 不走窗口的
#: 前端里它整个缺席，缺席就是"这一版没有这一层"（不是一张空表）。
API_DOC_GUI_HEADING = "## The window's module"
#: 文档里的"组"：一个 `## ` 标题开的那一段，`### ` 那一节属于它上面最近的**一组**。
#: 为什么要按组分：一节的身份是（组，标题，区间）—— 标题字符串本身指认不了一节（同一个名字可以
#: 在两处当标题，`## ` 那一行与它下面某个 `### ` 小节也是两种读法），所以"这一节的那一句摘要取自
#: 出口的哪一块"按组分辨（见 skill_doc.section_summary / _pointer_problems）。
API_DOC_GROUP_PREFIX = "## "
API_DOC_SECTION_PREFIX = "### "
API_DOC_VERSION_PREFIX = "- tool version: "
API_DOC_CONTEXT_PREFIX = "execution context: "
API_DOC_PARAM_HEADER = "| parameter | required | takes a value | type | help |"
API_DOC_PARAM_RULE = "|---|---|---|---|---|"
API_DOC_MODULE_HEADER = "| entry | needs an execution context | what it does |"
API_DOC_MODULE_RULE = "|---|---|---|"
API_DOC_CODE_HEADER = "| code | outcome | meaning |"
API_DOC_CODE_RULE = "|---|---|---|"
API_DOC_REFUSAL_HEADER = "| exception | raised when | exit code |"
API_DOC_REFUSAL_RULE = "|---|---|---|"
#: 不收参数的那一节写什么：判据按它把一节读成'不收参数'。
API_DOC_NO_PARAMETERS = "(no parameters)"
#: 开放取值（不是闭集）那一格写什么。
API_DOC_OPEN_VALUES = "(any value)"
#: 围栏块那两行定界符（渲染与判据读的是同一对常量：判据按'这一节下第一个围栏块'把示例读出来）。
#: 开头那行带语言标记（'python'），结尾那行只有三个反引号。
API_DOC_CODE_FENCE = "```"
API_DOC_CODE_FENCE_LANG = API_DOC_CODE_FENCE + "python"


#: `## The module` 那一节里那几句 + 一段**原样可跑**的示例（判据把它逐字喂给包装程序的 `py`）。
#: 那段示例住在一个围栏块里，所以它既要说得对、也要**真的跑得通**：散文说「每个脚本以 import mmdm
#: 开头」不算数，判据把下面那两行喂进去跑一遍才算。示例用的是票 02 之后的返回类型（会话命令返回
#: 解析好的对象，直接下标）。
API_DOC_MODULE_EXAMPLE_LEAD = (
    "Every script starts with import mmdm: the module is embedded in the program, so there is",
    "nothing to install. The two-line script below is the shortest one that really runs:",
    "",
    API_DOC_CODE_FENCE_LANG,
    "import mmdm",
    chr(112) + "rint(mmdm.invoke_operator(" + chr(34) + "state" + chr(34) + ")[" + chr(34) + "data" + chr(34) + "][" + chr(34) + "frame" + chr(34) + "])",
    API_DOC_CODE_FENCE,
)

#: `## Reading an answer` 那一节：常规答案里有什么、哪几样要点名才有、没点名的格子是缺席。
#: 这几句是**会话那一面共有的**，与逐条算子那一节不是同一类东西；它们从前挂在会话命令那一族底下
#: （那一族随票 08 整族删掉），今天住在这个存活的组里 —— 随包那三份文本要说全的那几句话在这里。
API_DOC_READING_LEAD = (
    "An ordinary answer carries the session's state and nothing else that costs something: the digest",
    "of the session's edit data, the bytes of the product this session's motion would write back and",
    "their sha, the identity of the batch the viewport would upload, the readings the window's panels",
    "hold, and how long each phase of the work has taken so far are absent from it. They appear only",
    "in the answer to a request that names them: mmdm.invoke_operator('evidence')['data'] produces the",
    "digest with the product's byte count and its sha, mmdm.invoke_operator('appearance')['data']",
    "produces the identity of the batch it would upload (a few counted cells, not a digest), that",
    "batch's content digest, the frame it is for, and its vertex and index counts, and the readings the",
    "panels hold and the phase accumulations are the control port's own on-demand blocks (the widgets",
    "request and the phases request). A cell a request did not name is absent too - not an empty value",
    "and not the copy of an earlier answer, because an answer says what the session answers now - so do",
    "not guess when a cell will be there: name it.",
)

#: `## The two previews` 那一节：哪一份是看的那一份、哪一份是交付读的那一份、怎么切、切到导出等什么。
API_DOC_PREVIEWS_LEAD = (
    "Which of a session's two previews a reading comes from is the mode the session is in, and the two",
    "are not interchangeable. The real-time preview is the one you look at: the world continues from",
    "the state it has and no scrub resets it, so it is what the person editing sees, and a reading",
    "taken there is not reproducible. The export preview is the one delivery and criteria read: the",
    "world runs from the start frame to the frame you ask for, so the same reading comes back bit for",
    "bit. The shortest path to a reproducible reading is therefore to switch the session to the export",
    "preview first and then ask for it.",
    "",
    "That mode is a cell of the session's own state, and three entries say it the same way: the entry",
    "parameter --preview declares it when the session is opened, the operator set_preview sets it (it",
    "sets the value it is given and never toggles, and a name that is not one of the two is refused by",
    "name instead of falling back to the default), and the window's View menu carries that same",
    "operator. A session whose window is a real one this platform can actually draw in opens in the",
    "real-time preview; every other session, and so every headless session, opens in the export",
    "preview.",
    "",
    "Switching to the export preview is synchronous and the operator answers when the work is done:",
    "the session rebuilds the world and runs it from the start frame to the frame the session stands",
    "on, pre-roll included. That is what a caller is waiting for, so nobody has to read a picture that",
    "has gone quiet. Switching back to the real-time preview pays none of that: the world carries on",
    "from the state it has, and going there and back leaves the export preview's readings exactly where",
    "they were.",
    "",
    "Editing means the same thing in both previews: the same edit writes the same bytes, bit for bit,",
    "so the real-time preview cannot reach the product - delivery and the bake read the export preview,",
    "and that holds whatever the session's own screen is showing. The other operator here is",
    "reset_physics: it discards the world's history and reseeds the world on the frame the session",
    "stands on, then carries on. It does not touch the motion, it does not move the frame number, and",
    "it is not an edit, so it leaves no undo entry. It does something only in the real-time preview,",
    "and is refused by name elsewhere.",
)

#: `## The window's module` 那一节那一段（表格整段来自出口那一块）。
API_DOC_GUI_LEAD = (
    "This package ships two programs: mmdm.exe, which has no window, and MikuMikuDream.exe, which is",
    "the one with a window. Both hold the module above; the window program holds a second module",
    "beside it, mmdm_gui, and that is the layer that asks the person something and waits for the",
    "answer. This document is rendered from the window program's export, so it is the copy that",
    "reports both layers: a program with no window reports the first and leaves this one out entirely",
    "(absent means \"this version has no such layer\", not \"it is here with nothing in it\").",
)

#: 界面层那一节的拒绝表前面那一句（与模块那一节的 `### Refusals` 同一件事，只是换成那一层的名字）。
API_DOC_GUI_REFUSAL_LEAD = (
    "A refusal from that module is one of the exception types below, and it means the same thing:",
    "nothing was done, and the same exit code comes back.",
)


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
    """一块出口（算子层那一块或界面层那一块）的入口表那几行：名字 / 要不要执行上下文 / 它做什么。"""
    return [(entry.get("name", ""), "yes" if entry.get("needs_context") else "no",
             entry.get("summary", ""))
            for entry in (block.get("entries") or [])]


def _refusal_rows(module_name, block):
    """一块出口的拒绝表那几行：`<模块名>.<异常名>` / 什么时候抛 / 它带哪个退出码。"""
    return [(module_name + "." + str(row.get("exception", "")), row.get("status", ""),
             str(row.get("exit_code", "")))
            for row in (block.get("refusals") or [])]


def visible_operators(payload):
    """出口里"可见"的算子（内部入口不写进文档：它们是验收器械，不是用户条目）。"""
    return [entry for entry in (payload.get("operators") or []) if entry.get("visible")]


def gui_module(payload):
    """出口里**界面层**那一块（`python_module_gui`）；这个前端没有那一层 -> None。

    缺席就是"没有这一层"（不是一个空块、也不是一张空表）：不走窗口的前端里那一块整个不出现，
    于是"这一版有什么"这句话在它上面答不出界面层 —— 那份文档正是由**报得出那一层**的出口渲染的。
    """
    block = (payload or {}).get("python_module_gui")
    return block if isinstance(block, dict) else None


def api_doc_lines(payload):
    """整份文档的每一行（渲染的唯一一处实现）。"""
    module = payload.get("python_module") or {}
    version = str(payload.get("version") or "")
    name = str(module.get("name") or "")
    out = []
    out.append(API_DOC_TITLE)
    out.append("")
    out.append("Generated file: the packager renders it from the --api-json output of the window")
    out.append("program in this package (MikuMikuDream.exe), whose export is the one that reports every")
    out.append("layer this version has, so every name below is a name that binary really has. Do not")
    out.append("edit it - the next build overwrites it.")
    out.append("")
    out.append(API_DOC_VERSION_PREFIX + version)
    out.append("- machine-readable exit schema: %s" % payload.get("schema", ""))
    out.append("")
    out.append(API_DOC_ENTRIES_HEADING)
    out.append("")
    out.append("The module is named " + name + " and is embedded in both programs this package")
    out.append("ships, so a script runs with mmdm.exe -b --python script.py. Both entries take the")
    out.append("operator name as the only positional argument, the parameters as keyword arguments, and")
    out.append("both return the result dict with the operator name, ok and log.")
    out.append("")
    out += list(API_DOC_MODULE_EXAMPLE_LEAD)
    out.append("")
    out += _table(API_DOC_MODULE_HEADER, API_DOC_MODULE_RULE, _module_rows(module))
    out.append("")
    out.append(API_DOC_CODES_HEADING)
    out.append("")
    out.append("One table, every front end: the code a caller reads does not depend on which front")
    out.append("end produced it.")
    out.append("")
    out += _table(API_DOC_CODE_HEADER, API_DOC_CODE_RULE,
                 [(row.get("code", ""), row.get("outcomes", ""), row.get("meaning", ""))
                  for row in (payload.get("exit_codes") or [])])
    out.append("")
    out.append(API_DOC_REFUSALS_HEADING)
    out.append("")
    out.append("A refusal means nothing was done: no file, no output directory, no edit, no undo")
    out.append("record. Each refusal is an exception type whose exit_code is the code below, whose")
    out.append("text is the same line the command line prints, and whose result is the same ok=false")
    out.append("result. An uncaught refusal ends the process with that code; a caught one leaves the")
    out.append("exit code to the script.")
    out.append("")
    out += _table(API_DOC_REFUSAL_HEADER, API_DOC_REFUSAL_RULE, _refusal_rows(name, module))
    gui = gui_module(payload)
    if gui is not None:
        out.append("")
        out.append(API_DOC_GUI_HEADING)
        out.append("")
        out += list(API_DOC_GUI_LEAD)
        out.append("")
        out += _table(API_DOC_MODULE_HEADER, API_DOC_MODULE_RULE, _module_rows(gui))
        out.append("")
        out += list(API_DOC_GUI_REFUSAL_LEAD)
        out.append("")
        out += _table(API_DOC_REFUSAL_HEADER, API_DOC_REFUSAL_RULE,
                      _refusal_rows(str(gui.get("name") or ""), gui))
    out.append("")
    out.append(API_DOC_READING_HEADING)
    out.append("")
    out += list(API_DOC_READING_LEAD)
    out.append("")
    out.append(API_DOC_PREVIEWS_HEADING)
    out.append("")
    out += list(API_DOC_PREVIEWS_LEAD)
    out.append("")
    out.append(API_DOC_OPERATORS_HEADING)
    out.append("")
    out.append("One section per visible entry. An internal entry (an acceptance instrument) is")
    out.append("registered and callable, but it is not listed here and not in --help.")
    for entry in visible_operators(payload):
        out.append("")
        out.append(API_DOC_SECTION_PREFIX + str(entry.get("name", "")))
        out.append("")
        out.append(str(entry.get("summary", "")))
        out.append("")
        out.append(API_DOC_CONTEXT_PREFIX +
                     ("required: %s" % ", ".join(entry.get("context_requirements") or [])
                      if entry.get("requires_context") else "not required"))
        out.append("")
        out.append("writes edit data: %s" % ("yes" if entry.get("writes_edit_data") else "no"))
        out.append("")
        params = entry.get("params") or []
        if params:
            #   类型那一列照抄出口那一格（param_type_name() 的写法），渲染侧一个类型名字都不写：
            #   它是**声明**的一部分，出处只有出口那一处。
            out += _table(API_DOC_PARAM_HEADER, API_DOC_PARAM_RULE,
                         [("--%s" % param.get("name", ""),
                           "yes" if param.get("required") else "no",
                           "yes" if param.get("takes_value") else "no",
                           str(param.get("type", "")),
                           param.get("help", ""))
                          for param in params])
        else:
            out.append(API_DOC_NO_PARAMETERS)
    while out and out[-1] == "":
        out.pop()
    return out


def api_doc_text(payload):
    """整份文档的文本（恒为 LF，末尾一个换行）。"""
    return chr(10).join(api_doc_lines(payload)) + chr(10)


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


def _rows_of(lines):
    """几行里属于表格的数据行（跳过表头与分隔行；单元已经反转义）。"""
    rows = []
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("|") or stripped in TABLE_HEADERS:
            continue
        rows.append([_uncell(cell) for cell in _split_row(stripped)])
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
    """文档解析回结构：{算子名: {"summary", "context", "writes", "params"}}。

    这是**判据那一侧**的读法，与 api_doc_lines() 的写法共用上面那组常量。
    """
    sections = {}
    state = {"name": None, "block": []}

    def flush():
        name = state["name"]
        if name is None:
            return
        summary, context, writes, params = "", "", "", {}
        for line in state["block"]:
            if line.startswith(API_DOC_CONTEXT_PREFIX):
                context = line[len(API_DOC_CONTEXT_PREFIX):].strip()
            elif line.startswith("writes edit data:"):
                writes = line.split(":", 1)[1].strip()
            elif line.strip().startswith("|"):
                continue
            elif line.strip() and not summary:
                summary = line.strip()
        for cells in _rows_of(state["block"]):
            if len(cells) >= 5 and cells[0].startswith("--"):
                params[cells[0][2:]] = (cells[1], cells[2], cells[3])
        sections[name] = {"summary": summary, "context": context, "writes": writes,
                             "params": params}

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


def _version_problems(payload, text):
    version = str(payload.get("version") or "")
    if not version:
        return ["version-missing: the exit reports no version, so the document cannot carry one"]
    found = text.count(version)
    if found == 1:
        return []
    return ["version-literal: the document carries the tool version %r %d times, expected exactly 1"
            " (the only one is the one the exit reports)" % (version, found)]


def _module_problems(payload, text):
    module = payload.get("python_module") or {}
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
        want_context = "yes" if entry.get("needs_context") else "no"
        got_context = row[1] if len(row) > 1 else ""
        if got_context != want_context:
            problems.append("entry-context: %s is documented as needing an execution context %r,"
                             " expected %r" % (want, got_context, want_context))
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
        got = (row[1] if len(row) > 1 else "", row[2] if len(row) > 2 else "")
        expected = (str(entry.get("outcomes", "")), str(entry.get("meaning", "")))
        if got != expected:
            problems.append("exit-code-meaning: exit code %s is documented as %r, expected %r"
                             % (want, got, expected))
    return problems


def _gui_module_problems(payload, text):
    """界面层那一块与 `## The window's module` 那一节**双向**对账 -> [点名的行]（空 = 一致）。

    与 _module_problems 同一条形状，只换了那一节：这一节是"这一版有哪几层"这句话在界面层上的那一半。
    两个方向都判：出口报了那一层而文档没写、文档写了而出口没报（含"出口整个没有这一层，文档却有一节"）。
    """
    gui = gui_module(payload)
    headings = [line.strip() for line in str(text or "").splitlines()]
    problems = []
    if gui is None:
        if API_DOC_GUI_HEADING in headings:
            problems.append("gui-section-extra: the document carries the %r section and this export"
                             " reports no interface layer at all (a front end with no such layer has no"
                             " such module)" % API_DOC_GUI_HEADING)
        return problems
    if API_DOC_GUI_HEADING not in headings:
        problems.append("gui-section-missing: this export reports the module %r and the document has no"
                         " %r section (that section is how 'which layers this version has' is written"
                         " down)" % (str(gui.get("name") or ""), API_DOC_GUI_HEADING))
        return problems
    name = str(gui.get("name") or "")
    rows = _table_after(text, API_DOC_GUI_HEADING) or []
    for entry in (gui.get("entries") or []):
        want = str(entry.get("name", ""))
        seen = [row for row in rows if row and row[0] == want]
        if not seen:
            problems.append("gui-entry-missing: the document does not document the module entry %s,"
                             " expected one row in %r" % (want, API_DOC_MODULE_HEADER))
            continue
        want_context = "yes" if entry.get("needs_context") else "no"
        got_context = seen[0][1] if len(seen[0]) > 1 else ""
        if got_context != want_context:
            problems.append("gui-entry-context: %s is documented as needing an execution context %r,"
                             " expected %r" % (want, got_context, want_context))
    for refusal in (gui.get("refusals") or []):
        want = name + "." + str(refusal.get("exception", ""))
        seen = [row for row in rows if row and row[0] == want]
        if not seen:
            problems.append("gui-refusal-missing: the document does not document the refusal %s,"
                             " expected one row in %r" % (want, API_DOC_REFUSAL_HEADER))
            continue
        row = seen[0]
        got = (row[1] if len(row) > 1 else "", row[2] if len(row) > 2 else "")
        expected = (str(refusal.get("status", "")), str(refusal.get("exit_code", "")))
        if got != expected:
            problems.append("gui-refusal-semantics: %s is documented as (raised when, exit code) = %r,"
                             " expected %r" % (want, got, expected))
    wanted = ([str(entry.get("name", "")) for entry in (gui.get("entries") or [])]
              + [name + "." + str(row.get("exception", "")) for row in (gui.get("refusals") or [])])
    for row_name in sorted({row[0] for row in rows if row} - set(wanted)):
        problems.append("gui-row-extra: the %r section of the document carries a row for %s, which"
                         " this export does not report" % (API_DOC_GUI_HEADING, row_name))
    return problems


def _operator_problems(payload, text):
    sections = api_doc_sections(text)
    wanted = {}
    for entry in visible_operators(payload):
        wanted[str(entry.get("name", ""))] = entry
    problems = []
    for name in sorted(wanted):
        entry = wanted[name]
        if name not in sections:
            problems.append("operator-missing: the document has no section for the operator %s, but"
                             " the exit reports it as visible (expected one %r heading)"
                             % (name, API_DOC_SECTION_PREFIX))
            continue
        section = sections[name]
        if section["summary"] != str(entry.get("summary", "")):
            problems.append("summary-drift: %s is documented with a different one-sentence summary"
                             " (%r)" % (name, section["summary"][:60]))
        want_context = ("required: %s" % ", ".join(entry.get("context_requirements") or [])
                        if entry.get("requires_context") else "not required")
        if section["context"] != want_context:
            problems.append("context-drift: %s is documented as needing %r, expected %r"
                             % (name, section["context"], want_context))
        want_params = {}
        for param in (entry.get("params") or []):
            want_params[str(param.get("name", ""))] = ("yes" if param.get("required") else "no",
                                                     "yes" if param.get("takes_value") else "no",
                                                     str(param.get("type", "")))
        for param in sorted(set(want_params) - set(section["params"])):
            problems.append("param-missing: %s does not document the parameter --%s, expected it in"
                             " its parameter table" % (name, param))
        for param in sorted(set(section["params"]) - set(want_params)):
            problems.append("param-extra: %s documents the parameter --%s, which the exit does not"
                             " declare" % (name, param))
        for param in sorted(set(want_params) & set(section["params"])):
            if section["params"][param] != want_params[param]:
                problems.append("param-drift: %s --%s is documented as (required, takes a value, type)"
                                 " = %r, expected %r" % (name, param, section["params"][param],
                                                         want_params[param]))
    for name in sorted(set(sections) - set(wanted)):
        problems.append("operator-extra: the document has a section for %s, which the exit does not"
                         " report as a visible operator" % name)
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


def api_doc_problems(payload, text):
    """文档 == 那个出口。-> [点名的行]（空 = 一致；每条都说清判了什么 / 期望 / 实际）。

    双向：出口有的可见算子文档里必须有（且**逐参数**对得上），文档有的算子出口里也必须有；
    出口报的两块模块（算子层与界面层）各与它自己那一节双向对账 —— 界面层那一块只在出口真的有那一层
    时才出现，所以"这一版有哪几层"这句话在文档里与出口里是同一个答案；
    另加一条消极判词：票 08 删掉的那一组（出口顶层那把键 / 文档里那一节）不许回来。
    """
    problems = _version_problems(payload, text)
    problems += _module_problems(payload, text)
    problems += _gui_module_problems(payload, text)
    problems += _operator_problems(payload, text)
    problems += _deleted_group_problems(payload, text)
    return problems


if __name__ == "__main__":
    import io
    import json
    import sys

    payload = json.load(io.open(sys.argv[1], encoding="utf-8"))
    sys.stdout.write(api_doc_text(payload))
