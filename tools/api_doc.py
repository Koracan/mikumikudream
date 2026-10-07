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
API_DOC_SESSION_HEADER = "| command | parameters | what it does |"
API_DOC_SESSION_RULE = "|---|---|---|"
#: 不收参数的那一格写什么：判据按**这一个词**把它读成"不收参数"（换一个词，两边就读不懂了）。
API_DOC_NO_PARAMS = "(none)"
#: 那一节里的**第二张表**：逐参数（每个参数一行：它什么意思、闭集接受哪几个值）。它为什么单独一张：
#: 命令那一张的参数格按名字列（包内那份索引就是按它数参数个数的），说明与合法取值放这里 —— 一列
#: 一个意思，判据按**列**读回来，不需要去猜一行文本里哪一段是名字。
API_DOC_SESSION_PARAM_HEADER = "| command | parameter | what it means | values it takes |"
API_DOC_SESSION_PARAM_RULE = "|---|---|---|---|"
#: 开放取值（不是闭集）那一格写什么：判据按**这一个词**把它读回"没有闭集"。
API_DOC_OPEN_VALUES = "(any value)"
#: 第二张表之前那几句（写死的文本，与渲染同一个文件）。
API_DOC_SESSION_PARAM_LEAD = (
    "Every parameter of every session command, one row each. They are all required and take a value",
    "(the session commands take positional arguments); the last column is the closed set of values the",
    "parameter accepts, or %s when it accepts any value." % API_DOC_OPEN_VALUES,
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
    out += _table(API_DOC_SESSION_HEADER, API_DOC_SESSION_RULE,
                  [(entry.get("name", ""), session_param_cell(entry.get("params")),
                    entry.get("summary", ""))
                   for entry in session_commands(payload)])
    param_rows = []
    for entry in session_commands(payload):
        for param in (entry.get("params") or []):
            if not isinstance(param, dict):
                continue
            values = [str(value) for value in (param.get("values") or [])]
            param_rows.append((entry.get("name", ""), param.get("name", ""),
                               param.get("help", ""),
                               ", ".join(values) if values else API_DOC_OPEN_VALUES))
    if param_rows:
        out.append("")
        out += list(API_DOC_SESSION_PARAM_LEAD)
        out.append("")
        out += _table(API_DOC_SESSION_PARAM_HEADER, API_DOC_SESSION_PARAM_RULE, param_rows)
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
            out.append("(no parameters)")
    while out and out[-1] == "":
        out.pop()
    return out


def api_doc_text(payload):
    """整份文档的文本（恒为 LF，末尾一个换行）。"""
    return chr(10).join(api_doc_lines(payload)) + chr(10)


TABLE_HEADERS = (API_DOC_PARAM_HEADER, API_DOC_PARAM_RULE, API_DOC_MODULE_HEADER,
                 API_DOC_MODULE_RULE, API_DOC_CODE_HEADER, API_DOC_CODE_RULE,
                 API_DOC_REFUSAL_HEADER, API_DOC_REFUSAL_RULE, API_DOC_SESSION_HEADER,
                 API_DOC_SESSION_RULE, API_DOC_SESSION_PARAM_HEADER, API_DOC_SESSION_PARAM_RULE)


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


def session_param_cell(params):
    """命令那一张表的参数格：按声明顺序列出**名字**（逗号分隔）；不收参数写 API_DOC_NO_PARAMS。

    说明与合法取值**不挤在这一格**里：它们在那张逐参数表里（一行一个参数，一列一个意思）。这一格
    的读法（api_doc_session_commands）因此与既有消费者（包内那份索引按它数参数个数）逐字相同。
    """
    names = []
    for param in (params or []):
        names.append(str(param.get("name", "")) if isinstance(param, dict) else str(param))
    return ", ".join(names) if names else API_DOC_NO_PARAMS


def session_param_names(cell):
    """命令表那一格 -> 参数名列表（渲染与判据读的是这一对函数，两处不会各自长成一套）。"""
    text = str(cell).strip()
    return [] if text == API_DOC_NO_PARAMS else [part.strip() for part in text.split(",")]


def _table_rows_after_header(text, header):
    """某一张表的数据行（从它表头那一行往下读到**第一行不是表格行**为止）-> 列表；表头不在 -> None。

    为什么按表头读、不按标题读：会话那一节里有**两张**表（命令一张、逐参数一张），按标题读到下一个
    标题之前会把参数行当成命令行。表头那一行是渲染与判据共用的常量。
    """
    lines = text.splitlines()
    if header not in lines:
        return None
    rows = []
    for line in lines[lines.index(header) + 1:]:
        stripped = line.strip()
        if stripped.startswith("|"):
            rows.extend(_rows_of([line]))
            continue
        if rows:
            break
    return rows


def api_doc_session_rows(text):
    """那一节命令表 -> {名字: {"params": [参数名], "summary": 那一句}}；那一节不在 -> None。"""
    if API_DOC_SESSION_HEADING not in text:
        return None
    rows = _table_rows_after_header(text, API_DOC_SESSION_HEADER)
    if rows is None:
        return None
    found = {}
    for cells in rows:
        if len(cells) < 2:
            continue
        found[cells[0]] = {"params": session_param_names(cells[1]),
                           "summary": cells[2] if len(cells) > 2 else ""}
    return found


def api_doc_session_commands(text):
    """文档里那一节会话命令 -> {名字: [参数名]}；那一节不在 -> None（判据按 None 报"缺一节"）。"""
    rows = api_doc_session_rows(text)
    return None if rows is None else {name: row["params"] for name, row in rows.items()}


def api_doc_session_params(text):
    """那一节逐参数表 -> {命令: {参数: (说明, [合法取值])}}；那张表不在 -> {}。

    这是**判据那一侧**的读法，与 api_doc_lines() 里那一张表的写法共用上面那组常量：合法取值那一列
    写 API_DOC_OPEN_VALUES = 没有闭集（读回来是空列表）。
    """
    found = {}
    for cells in (_table_rows_after_header(text, API_DOC_SESSION_PARAM_HEADER) or []):
        if len(cells) < 4:
            continue
        values = ([] if cells[3] == API_DOC_OPEN_VALUES
                  else [part.strip() for part in cells[3].split(",") if part.strip()])
        found.setdefault(cells[0], {})[cells[1]] = (cells[2], values)
    return found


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
    """出口里那一块会话命令 == 文档那一节：名字双向，每条那一行的参数名与摘要逐字，逐参数再双向。

    参数那一层判三样：名字集合（命令表那一格）、**说明**与**合法取值**（逐参数表那两列）。于是
    "改了出口没重渲文档"与"只改了文档里的说明 / 合法取值"两个方向都红，并点名那一条命令与那一个参数。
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
