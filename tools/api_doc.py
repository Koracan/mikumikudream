#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内那份 Python API 文档：**渲染**与**判据**用的同一个形状（一份实现）。

它整份内容只来自两处：`mmdm --api-json` 报的那份 JSON（本文件的 api_doc_text(payload)），
以及下面写死的英文句子。**没有生成时间、没有绝对路径、版本字面量只有一处**（= 出口报的那个），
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
#: 文档里的"组"：一个 `## ` 标题开的那一段，`### ` 那一节属于它上面最近的**一组**。
#: 为什么要按组分：`dump_bones` 这个名字**两处都用**（一个可见算子、一条会话命令），所以
#: "这一节的那一句摘要取自出口的哪一块"只能按组分辨，不能只按标题字符串查表 —— 按标题查表的话
#: 命令那一节会取到算子那一句，而判据必须看得见这件事（见 skill_doc.section_summary / _pointer_problems）。
API_DOC_GROUP_PREFIX = "## "
API_DOC_SECTION_PREFIX = "### "
API_DOC_VERSION_PREFIX = "- tool version: "
API_DOC_CONTEXT_PREFIX = "execution context: "
API_DOC_PARAM_HEADER = "| parameter | required | takes a value | help |"
API_DOC_PARAM_RULE = "|---|---|---|---|"
API_DOC_MODULE_HEADER = "| entry | needs an execution context | what it does |"
API_DOC_MODULE_RULE = "|---|---|---|"
API_DOC_CODE_HEADER = "| code | outcome | meaning |"
API_DOC_CODE_RULE = "|---|---|---|"
API_DOC_REFUSAL_HEADER = "| exception | raised when | exit code |"
API_DOC_REFUSAL_RULE = "|---|---|---|"
API_DOC_SESSION_HEADING = "## Session commands"
#: 会话命令那一族与算子那一族**同形**：每条命令一节（`### <命令名>` + 出口那一句摘要 + 一张
#: 三列表），于是这一组里不再有"命令总表"与"逐参数表"那两张 —— 旧那两张已经删掉（它们隔得远，
#: 读一件事要在两张表之间来回拼）。
#: 那一族每一行参数的**必填**那一格：一个名字两条路之后，这一族里真的出现了"可以省掉"的参数
#: （--model 那条路是一根钉子）。它照抄出口里那一格 —— 与算子那张表报的是同一个值。
API_DOC_SESSION_PARAM_HEADER = "| parameter | what it means | values it takes | required |"
API_DOC_SESSION_PARAM_RULE = "|---|---|---|---|"
#: 不收参数的那一节写什么：两个族**逐字相同**的那一个词，判据按它把一节读成"不收参数"。
API_DOC_NO_PARAMETERS = "(no parameters)"
#: 开放取值（不是闭集）那一格写什么：判据按**这一个词**把它读回"没有闭集"。
API_DOC_OPEN_VALUES = "(any value)"
#: 围栏块那两行定界符（渲染与判据读的是同一对常量：判据按"这一节下第一个围栏块"把示例读出来）。
#: 开头那行带语言标记（`python`），结尾那行只有三个反引号。
API_DOC_CODE_FENCE = "```"
API_DOC_CODE_FENCE_LANG = API_DOC_CODE_FENCE + "python"
#: `## The module` 那一节里那几句 + 一段**原样可跑**的示例（判据把它逐字喂给包装程序的 `py`）。
#: 那段示例住在一个围栏块里，所以它既要说得对、也要**真的跑得通**：散文说「每个脚本以 import mmdm
#: 开头」不算数，判据把下面那两行喂进去跑一遍才算。示例用的是票 02 之后的返回类型（会话命令返回
#: 解析好的对象，直接下标）。
API_DOC_MODULE_EXAMPLE_LEAD = (
    "Every script starts with import mmdm: the module is embedded in that binary, so there is",
    "nothing to install. The two-line script below is the shortest one that really runs:",
    "",
    API_DOC_CODE_FENCE_LANG,
    "import mmdm",
    chr(112) + "rint(mmdm.session.state()[" + chr(34) + "frame" + chr(34) + "])",
    API_DOC_CODE_FENCE,
)

#: 那一族第一个 `### ` 之前那几段（写死的文本，与渲染同一个文件）：「每个参数都必填、都收值」
#: 在这一族里**只说这一次**，逐条那一节只说它自己（与算子那一族同一条规矩）。
#:
#: 导语后面还挂着那两段（常规答案里有什么 / 两种预览的分工）与一段**原样可跑**的示例：这两件事是
#: 整族共有的，塞进逐条命令那一节就不是"一条命令是什么"了；示例也只能住在这里 —— `### ` 一出现，
#: 读法（api_doc_session_sections）就会把后面那几行当成一条命令的几行。
API_DOC_SESSION_LEAD = (
    "Every session command below takes its parameters as positional arguments, and every parameter it",
    "lists takes a value; the table says which of them the entry requires (leave out the ones it does",
    "not require). A parameter whose own sentence says it belongs to the headless entry is not taken by",
    "this entry at all: naming it is refused by name and nothing is done, so a switch of the command",
    "line never disappears into a run that looks fine.",
    "Each section's table says what that parameter means and",
    "the closed set of values it accepts, or %s when it accepts any value." % API_DOC_OPEN_VALUES,
    "Every one of them returns the session state as data: the parsed object itself, so index it",
    "directly (state()['frame']). log() is the one exception - it returns the list of strings this",
    "session has logged.",
    "",
    "An ordinary answer carries that state and nothing else that costs something: the digest of the",
    "session's edit data, the bytes of the product this session's motion would write back and their",
    "sha, the identity of the batch the viewport would upload and the content digest of those",
    "bytes, the readings the window's panels",
    "hold, and how long each phase of the work has taken so far are absent from it. They appear only",
    "in the answer that names them, and a cell a request did not name is absent too - not an empty",
    "value and not the copy of an earlier answer - so do not guess when a cell will be there: name it.",
    "mmdm.session.digest(scope, frame, start_frame, preview) produces the content digest (sha256) of",
    "one scope of this session's bytes; mmdm.session.evidence() produces the product's byte count and",
    "sha; mmdm.session.appearance() produces the identity of the batch it would upload (a few counted"
    " cells, not a digest), that batch's content digest, the frame it is for, and its vertex and index"
    " counts; the readings the panels hold and the phase accumulations are the control",
    "port's own on-demand blocks (the widgets request and the phases request).",
    "",
    "Which of a session's two previews a reading comes from is the mode the session is in, and the two",
    "are not interchangeable. The real-time preview is the one you look at: the world continues from",
    "the state it has and no scrub resets it, so it is what the person editing sees, and a reading",
    "taken there is not reproducible. The export preview is the one delivery and criteria read: the",
    "world runs from the start frame to the frame you ask for, so the same reading comes back bit for",
    "bit. The shortest path to a reproducible reading is therefore to switch the session to the export",
    "preview first and then ask for it: --preview names the mode when the session is opened (export or",
    "real-time, and export is the one a session runs unless it is asked for the other), and the mode is",
    "how the session is looked at - it is not part of the edit data and does not travel in a project",
    "file.",
    "",
    "That mode is a cell of the session's own state, and three entries say it the same way: the entry",
    "parameter --preview declares it when the session is opened, the session command set_preview sets",
    "it (it sets the value it is given and never toggles, and a name that is not one of the two is",
    "refused by name instead of falling back to the default), and the window's View menu carries that",
    "same command. A session whose window is a real one this platform can actually draw in opens in",
    "the real-time preview; every other session, and so every headless session, opens in the export",
    "preview.",
    "",
    "Switching to the export preview is synchronous and the command answers when the work is done: the",
    "session rebuilds the world and runs it from the start frame to the frame the session stands on,",
    "pre-roll included. That is what a caller is waiting for, and the answer names it, so nobody has to",
    "read a picture that has gone quiet. Switching back to the real-time preview pays none of that: the",
    "world carries on from the state it has, and going there and back leaves the export preview's",
    "readings exactly where they were.",
    "",
    "Editing means the same thing in both previews: the same edit writes the same bytes, bit for bit,",
    "so the real-time preview cannot reach the product - delivery and the bake read the export preview,",
    "and that holds whatever the session's own screen is showing. reset_physics is the other session",
    "command here: it discards the world's history and reseeds the world on the frame the session",
    "stands on, then carries on. It does not touch the motion, it does not move the frame number, and",
    "it is not an edit, so it leaves no undo entry. It does something only in the real-time preview:",
    "the export preview runs from the start frame again on every read, so it has no history to discard",
    "there and the command is refused by name.",
    "",
    "The first script below prints the cells an ordinary answer carries, and then the cells that naming",
    "those two reads adds to them - exactly the difference the first two paragraphs above are about:",
    "",
    API_DOC_CODE_FENCE_LANG,
    "import mmdm",
    "",
    "ordinary = set(mmdm.session.state())",
    "print(sorted(ordinary))",
    "print(sorted(set(mmdm.session.evidence()) - ordinary))",
    "print(sorted(set(mmdm.session.appearance()) - ordinary))",
    API_DOC_CODE_FENCE,
    "",
    "The second script below reads and moves that mode cell, so which preview a session is in is",
    "something a script asks the session for instead of something it is told about in a comment:",
    "",
    API_DOC_CODE_FENCE_LANG,
    "import mmdm",
    "",
    "print(mmdm.session.state()[" + chr(34) + "preview" + chr(34) + "])",
    "mmdm.session.set_preview(" + chr(34) + "real-time" + chr(34) + ")",
    "print(mmdm.session.state()[" + chr(34) + "preview" + chr(34) + "])",
    "mmdm.session.set_preview(" + chr(34) + "export" + chr(34) + ")",
    "print(mmdm.session.state()[" + chr(34) + "preview" + chr(34) + "])",
    API_DOC_CODE_FENCE,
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


def visible_operators(payload):
    """出口里"可见"的算子（内部入口不写进文档：它们是验收器械，不是用户条目）。"""
    return [entry for entry in (payload.get("operators") or []) if entry.get("visible")]


def session_commands(payload):
    """出口里那一族会话命令（每一条：名字 / 它收的参数 / 一句英文接口文本）。"""
    block = payload.get("session")
    return block if isinstance(block, list) else []


def api_doc_lines(payload):
    """整份文档的每一行（渲染的唯一一处实现）。"""
    module = payload.get("python_module") or {}
    version = str(payload.get("version") or "")
    name = str(module.get("name") or "")
    out = []
    out.append(API_DOC_TITLE)
    out.append("")
    out.append("Generated file: the packager renders it from the --api-json output of the mmdm.exe")
    out.append("in this package, so every name below is a name that binary really has. Do not edit")
    out.append("it - the next build overwrites it.")
    out.append("")
    out.append(API_DOC_VERSION_PREFIX + version)
    out.append("- machine-readable exit schema: %s" % payload.get("schema", ""))
    out.append("")
    out.append(API_DOC_ENTRIES_HEADING)
    out.append("")
    out.append("The module is named " + name + " and is embedded in mmdm.exe; a script runs with")
    out.append("mmdm.exe -b --python script.py. Both entries take the operator name as the only")
    out.append("positional argument, the parameters as keyword arguments, and both return the")
    out.append("result dict with the operator name, ok and log.")
    out.append("")
    out += list(API_DOC_MODULE_EXAMPLE_LEAD)
    out.append("")
    out += _table(API_DOC_MODULE_HEADER, API_DOC_MODULE_RULE,
                 [(entry.get("name", ""),
                   "yes" if entry.get("needs_context") else "no",
                   entry.get("summary", ""))
                  for entry in (module.get("entries") or [])])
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
    out += _table(API_DOC_REFUSAL_HEADER, API_DOC_REFUSAL_RULE,
                 [(name + "." + str(row.get("exception", "")),
                   row.get("status", ""),
                   str(row.get("exit_code", "")))
                  for row in (module.get("refusals") or [])])
    out.append("")
    out.append(API_DOC_SESSION_HEADING)
    out.append("")
    out.append("The session this front end is driving: a script or an outside driver calls these")
    out.append("names to read and change the session in the window. Every one of them is a method")
    out.append("of the session object (%s.session.<name>); a command this context cannot run is" % name)
    out.append("refused by name, and a refusal means nothing was done.")
    out.append("")
    out += list(API_DOC_SESSION_LEAD)
    for entry in session_commands(payload):
        out.append("")
        out.append(API_DOC_SECTION_PREFIX + str(entry.get("name", "")))
        out.append("")
        out.append(str(entry.get("summary", "")))
        out.append("")
        params = [param for param in (entry.get("params") or []) if isinstance(param, dict)]
        if params:
            out += _table(API_DOC_SESSION_PARAM_HEADER, API_DOC_SESSION_PARAM_RULE,
                          [(param.get("name", ""), param.get("help", ""),
                            session_param_values(param.get("values")),
                            "yes" if param.get("required") else "no")
                           for param in params])
        else:
            out.append(API_DOC_NO_PARAMETERS)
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
            out += _table(API_DOC_PARAM_HEADER, API_DOC_PARAM_RULE,
                         [("--%s" % param.get("name", ""),
                           "yes" if param.get("required") else "no",
                           "yes" if param.get("takes_value") else "no",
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
                 API_DOC_REFUSAL_HEADER, API_DOC_REFUSAL_RULE, API_DOC_SESSION_PARAM_HEADER,
                 API_DOC_SESSION_PARAM_RULE)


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


def _fold_line(text):
    """一句话折成一行（与 _cell 对换行的处理**同一条规则**）：摘要那一格才能与出口那一句逐字比。"""
    return (str(text).replace(chr(13) + chr(10), " ").replace(chr(10), " ")
            .replace(chr(13), " "))


def session_param_values(values):
    """闭集那一格：逐个列出（逗号分隔，**顺序 = 出口那一串**）；不是闭集写 API_DOC_OPEN_VALUES。

    渲染与判据读的是这一个函数：两处各写一份的话，"闭集变了没重渲"就会变成"判据读不懂自己渲染的
    那一份"。
    """
    names = [str(value) for value in (values or [])]
    return ", ".join(names) if names else API_DOC_OPEN_VALUES


def _group_lines(text, heading):
    """heading 那一节到**下一个 `## ` 标题之前**的那几行；heading 不在 -> None。

    组这一层是必需的：`### dump_bones` 这个名字两处都用（算子一处、会话命令一处），
    按标题字符串在整份文档里找一节会把两处读成一处。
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

    一段里可以不止一个围栏块：那一族的导语现在挂着两个（读那些格的、与读这一格模式的），
    所以"取第几个"单独写成一层（_fenced_example / api_doc_session_preview_example），
    两个读法共用这一份扫描。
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


def api_doc_session_example(text):
    """`## Session commands` 那一节里**第一个**围栏块的内容（同一份读法，同一批常量）；没有 -> None。

    那一族里那段示例住在**第一条命令之前**的导语里（每一节自己的那几行里没有围栏块），所以"这一组
    的第一个围栏块"就是它 —— 判据把它逐字喂给包装程序的 `py`，跑给文档自己看。
    """
    block = _group_lines(text, API_DOC_SESSION_HEADING)
    return None if block is None else _fenced_example(block)


def api_doc_session_preview_example(text):
    """那一节导语里**第二个**围栏块的内容（那一格模式：读它、切它）；不到两个 -> None。

    与第一段（点名那两样多出来的格）分开取：判据把两段各自**逐字**喂给包装程序的 `py`，
    所以"哪一段是判据跑过的那一段"必须由这一个读法说清，而不是按围栏块在文本里的位置现猜。
    """
    block = _group_lines(text, API_DOC_SESSION_HEADING)
    if block is None:
        return None
    blocks = _fenced_examples(block)
    return blocks[1] if len(blocks) > 1 else None


def api_doc_session_sections(text):
    """`## Session commands` 之下每一节 -> [{名字, 摘要, 参数行}]（顺序 = 文档里的顺序）。

    那一节不在 -> None。**渲染与判据读的是同一组常量**：一节 = `### ` 标题 + 第一个非空行
    （那一句摘要）+ 一张 API_DOC_SESSION_PARAM_HEADER 开头的三列表（不收参数的那一节写
    API_DOC_NO_PARAMETERS）。这就是"文档漏了一条命令 / 少了一个参数名"能被判出来的那一半。
    """
    block = _group_lines(text, API_DOC_SESSION_HEADING)
    if block is None:
        return None
    sections = []
    state = None
    for line in block:
        stripped = line.strip()
        if line.startswith(API_DOC_SECTION_PREFIX):
            state = {"name": line[len(API_DOC_SECTION_PREFIX):].strip(), "summary": "", "rows": []}
            sections.append(state)
            continue
        if state is None:
            continue
        if stripped.startswith("|"):
            if stripped in (API_DOC_SESSION_PARAM_HEADER, API_DOC_SESSION_PARAM_RULE):
                continue
            state["rows"].append([_uncell(cell) for cell in _split_row(stripped)])
        elif stripped and not state["summary"]:
            state["summary"] = stripped
    return sections


def api_doc_session_rows(text):
    """那一节 -> {名字: {"params": [参数名], "summary": 那一句, "detail": {参数: (说明, [取值])}}}。

    那一节不在 -> None（判据按 None 报"缺一节"）。参数名的顺序 = 那一张表里的行序；说明与合法取值
    是**同一张表**的后两列（一列一个意思，判据按列读回来）。
    """
    sections = api_doc_session_sections(text)
    if sections is None:
        return None
    found = {}
    for section in sections:
        detail = {}
        for cells in section["rows"]:
            if len(cells) < 3:
                continue
            values = ([] if cells[2] == API_DOC_OPEN_VALUES
                      else [part.strip() for part in cells[2].split(",") if part.strip()])
            detail[cells[0]] = (cells[1], values)
        found[section["name"]] = {"params": list(detail), "summary": section["summary"],
                                  "detail": detail}
    return found


def api_doc_session_commands(text):
    """文档里那一节会话命令 -> {名字: [参数名]}；那一节不在 -> None（判据按 None 报"缺一节"）。"""
    rows = api_doc_session_rows(text)
    return None if rows is None else {name: row["params"] for name, row in rows.items()}


def api_doc_session_params(text):
    """文档里那一族逐参数 -> {命令: {参数: (说明, [合法取值])}}；那一节不在 -> {}。"""
    rows = api_doc_session_rows(text)
    return {} if rows is None else {name: row["detail"] for name, row in rows.items()}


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
            if len(cells) >= 4 and cells[0].startswith("--"):
                params[cells[0][2:]] = (cells[1], cells[2])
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
                                                     "yes" if param.get("takes_value") else "no")
        for param in sorted(set(want_params) - set(section["params"])):
            problems.append("param-missing: %s does not document the parameter --%s, expected it in"
                             " its parameter table" % (name, param))
        for param in sorted(set(section["params"]) - set(want_params)):
            problems.append("param-extra: %s documents the parameter --%s, which the exit does not"
                             " declare" % (name, param))
        for param in sorted(set(want_params) & set(section["params"])):
            if section["params"][param] != want_params[param]:
                problems.append("param-drift: %s --%s is documented as (required, takes a value) = %r,"
                                 " expected %r" % (name, param, section["params"][param],
                                                   want_params[param]))
    for name in sorted(set(sections) - set(wanted)):
        problems.append("operator-extra: the document has a section for %s, which the exit does not"
                         " report as a visible operator" % name)
    return problems


def _param_detail(entry):
    """出口里一条会话命令的参数 **->** {名字: (说明, [合法取值])}（名字顺序由列表本身给定）。"""
    detail = {}
    for param in (entry.get("params") or []):
        if not isinstance(param, dict):
            continue
        detail[str(param.get("name", ""))] = (str(param.get("help", "")),
                                              [str(value) for value in (param.get("values") or [])])
    return detail


def session_section_problems(payload, text):
    """出口里那一块会话命令 == 文档那一组：名字双向，每一条那一节的参数名与摘要逐字，逐参数再双向。

    参数那一层判三样：名字集合与**顺序**（那一节表里的行序）、**说明**与**合法取值**（同表后两列）。
    于是"改了出口没重渲文档"与"只改了文档里的说明 / 合法取值"两个方向都红，并点名那一条命令与那
    一个参数。这一节与算子那一族同形 ⇒ 这**一份**读法就是那一节唯一的读法。
    """
    wanted = {}
    for entry in session_commands(payload):
        wanted[str(entry.get("name", ""))] = {
            "params": [str(param.get("name", "")) if isinstance(param, dict) else str(param)
                       for param in (entry.get("params") or [])],
            "summary": _fold_line(entry.get("summary", "")),
            "detail": _param_detail(entry),
        }
    if not wanted:
        return ["session-block: the exit reports no session command at all, so the document can only"
                 " list nothing"]
    found = api_doc_session_rows(text)
    if found is None:
        return ["session-section: the document has no %r section (the exit reports %d session commands)"
                 % (API_DOC_SESSION_HEADING, len(wanted))]
    found_detail = api_doc_session_params(text)
    problems = []
    for name in sorted(set(wanted) - set(found)):
        problems.append("session-command-missing: the document does not document the session command %s,"
                         " which the exit reports" % name)
    for name in sorted(set(found) - set(wanted)):
        problems.append("session-command-extra: the document documents the session command %s, which the"
                         " exit does not report" % name)
    for name in sorted(set(wanted) & set(found)):
        if found[name]["params"] != wanted[name]["params"]:
            problems.append("session-command-params: %s is documented as taking %r, the exit declares %r"
                             % (name, found[name]["params"], wanted[name]["params"]))
        if found[name]["summary"] != wanted[name]["summary"]:
            problems.append("session-command-summary: %s is documented as %r, the exit says %r"
                             % (name, found[name]["summary"], wanted[name]["summary"]))
        want_detail = wanted[name]["detail"]
        have_detail = found_detail.get(name, {})
        for param in sorted(set(want_detail) - set(have_detail)):
            problems.append("session-command-parameter-missing: %s does not document the parameter %s of the"
                             " session command %s (its what-it-means and the values it takes), expected one"
                             " row in %r" % (name, param, name, API_DOC_SESSION_PARAM_HEADER))
        for param in sorted(set(have_detail) - set(want_detail)):
            problems.append("session-command-parameter-extra: the document documents the parameter %s of the"
                             " session command %s, which the exit does not declare" % (param, name))
        for param in sorted(set(want_detail) & set(have_detail)):
            if have_detail[param] != want_detail[param]:
                problems.append("session-command-parameter: %s %s is documented as (what it means, values)"
                                 " = %r, the exit declares %r"
                                 % (name, param, have_detail[param], want_detail[param]))
    return problems


def api_doc_problems(payload, text):
    """文档 == 那个出口。-> [点名的行]（空 = 一致；每条都说清判了什么 / 期望 / 实际）。

    双向：出口有的可见算子文档里必须有（且**逐参数**对得上），文档有的算子出口里也必须有；
    会话命令那一节同一条规矩（名字与参数都双向）。
    """
    problems = _version_problems(payload, text)
    problems += _module_problems(payload, text)
    problems += session_section_problems(payload, text)
    problems += _operator_problems(payload, text)
    return problems


if __name__ == "__main__":
    import io
    import json
    import sys

    payload = json.load(io.open(sys.argv[1], encoding="utf-8"))
    sys.stdout.write(api_doc_text(payload))
