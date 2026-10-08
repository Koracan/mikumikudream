#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内那份 SKILL：**渲染**与**判据**用的同一个形状（一份实现）。

它是本仓的第二份生成文档，与那份 Python API 文档（tools/api_doc.py）**同一趟**产出、读**同一个**
机器可读出口（`mmdm.exe --api-json`）：SKILL 自己只有 name / description 头（harness 的目录里显示的
就是这两格）、一段简介、以及**指向 ./PYTHON-API.md 的一行一节索引**（行号区间 + 那一节的一句话摘要）。
它不写第二份算子表或会话命令表 —— 指针就是那个机制，散文源（tools/skill_prose.md）不是数据的抄本。

为什么"渲染"与"判据"必须共用这一份：SKILL 里那些行号是对着**那份文档**数出来的，而文档是 api_doc
从出口渲染的。判据若另写一套解析，"指针指歪了"永远判不出来 —— 于是这里有
`skill_doc_problems(payload, doc_text, skill_text)`：

  * **双向**：SKILL 里出现的名字集合 == 出口**经那一个渲染器**产出的那一节的集合（少一节 / 多一节
    都点名）；
  * 每条指针的区间**首行就是那一节的标题**（标题原文，不是它的转述），而且区间数 == 文档里那几节的
    数量、顺序也是文档里的顺序；
  * 区间末行就是那节真正的最后一行；SKILL 不含表（第二份算子表 / 会话命令表不许在这里长出来）。
  * 指针上那一句摘要：**算子**与**会话命令**那两族都必须与文档自己显示的那一句逐字相同（判据解析渲染
    出来的那份文档，不从出口另取一份 —— 两份文档互相对账那种东西不做）；**固定那五节**没有可导出的
    摘要，那一句写在本文件里（那五节在渲染器里也是固定文本，所以这一句同样漂不了）。
    一句摘要取自出口的哪一块**按组分辨**：`### dump_bones` 这个名字算子一处、会话命令一处，只按标题
    字符串查表的话命令那一行会取到算子那一句 —— 所以下标那一节的身份是（组，标题，区间）。

逐字节可复现：没有时间戳、没有绝对路径（构建机路径那一条由 tests 的判据搜针）。行尾由**两棵树各自的
规则**管住，谁也不靠仓库根通配（ADR-0016）：

  * 散文源住在 `tools/` 里（`tools/.gitattributes` 的 `* text eol=lf` 已经覆盖它），而渲染器读
    它时按 `splitlines()` 归一化、再用 LF 拼回去 ⇒ 同一份内容在任何检出配置下都渲染出同一串字节；
  * 包内那一份写在**暂存根**下（tools/pack_portable.py 的 write_staging_attributes 给了
    `* text eol=lf`）—— 与它旁边那份文档落在**同一条**规则上。

用法：

    doc_text = api_doc.api_doc_text(payload)                  # 同一趟里的那一份文档
    text = skill_doc_text(payload, doc_text)                  # 打包时写进暂存目录
    problems = skill_doc_problems(payload, doc_text, text)    # 判据（空列表 = 一致）
"""
import collections
import io
import os
import re

import api_doc

#: 包内路径：与那份文档同层、同一个目录（docs/）。
SKILL_DOC_DIR = api_doc.API_DOC_DIR
SKILL_DOC_NAME = "SKILL.md"
SKILL_DOC_PATH = "%s/%s" % (SKILL_DOC_DIR, SKILL_DOC_NAME)

#: 生成器键（tools/pack_portable.py 按它认"这一份是渲染出来的"；repo:<路径> 那一族是按字节搬）。
GENERATED_SKILL_DOC = "skill"

#: 散文源：与生成器**并排**（不是 docs/：那里只讲环境与构建）。它写 frontmatter + 简介 + 指针那一节的
#: 引导语；**指针行一行都不在这里**——那些行号是这里对着文档数出来的。
PROSE_NAME = "skill_prose.md"
PROSE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), PROSE_NAME)

#: 指的那一份文档（与 SKILL 同层；被复制出去时它们一起走）。
SKILL_REFERENCE = "./" + api_doc.API_DOC_NAME

#: frontmatter：harness 的目录里显示的就是这两格。
SKILL_FRONTMATTER = "---"
SKILL_NAME_KEY = "name:"
SKILL_DESCRIPTION_KEY = "description:"

#: 指针行的形状：`- <那一节的首行> -> ./PYTHON-API.md:<首行>-<末行>, <那一节的一句话摘要>`。
#: 那一节的首行就是它的**标题原文**（`## …` / `### …`），所以"区间首行 == 那一节的标题"这句话
#: 判起来是逐字相等，不需要第二套"名字 -> 标题"的对应表。区间那两格用**冒号**起头、不写 "lines"
#: 那个词；区间与摘要之间是**一个逗号加一个空格**（渲染与判据共用下面三个常量）。
SKILL_POINTER_PREFIX = "- `"
SKILL_POINTER_MIDDLE = "` -> %s:" % SKILL_REFERENCE
SKILL_POINTER_SUMMARY_SEP = ", "

#: 固定那几节的一句话摘要：它们在渲染器（api_doc）里是**写死的文本**，出口没有对应的 summary 可给，
#: 所以这几句也写死在生成器里 —— 写死的那一节与写死的这一句是同一份渲染的两个部分，漂不了。
#: 键是标题**原文**（与文档里那一行逐字相同）。
FIXED_SECTION_SUMMARIES = (
    (api_doc.API_DOC_ENTRIES_HEADING,
     "the module a script imports: its name and the two entry points every operator is called through"),
    (api_doc.API_DOC_CODES_HEADING,
     "the one exit-code table every front end shares, from judged yes to no such entry"),
    (api_doc.API_DOC_REFUSALS_HEADING,
     "what a refusal means, which exception carries it, and the exit code that exception leaves"),
    (api_doc.API_DOC_SESSION_HEADING,
     "the session commands that read and change what the window the user is looking at shows"),
    (api_doc.API_DOC_OPERATORS_HEADING,
     "one section below per visible operator, each with what it does and the parameters it takes"),
)

#: 文档里"一节" = 一个标题行、"一组" = 一个 `## ` 标题开的那一段。两个前缀与渲染器共用 api_doc
#: 那两个常量（两处各自写一份的话，渲染器换一个前缀，判据就再也读不懂自己渲染出的那一份）。
DOC_HEADING_PREFIXES = (api_doc.API_DOC_GROUP_PREFIX, api_doc.API_DOC_SECTION_PREFIX)


def prose_lines():
    """散文源的每一行（**按 splitlines() 归一化**：渲染结果不随检出行尾变）。

    读的是字节再按行拆：CRLF 的检出与 LF 的检出渲染出**同一串**字节，所以这一份不需要仓库根的
    行尾规则（那正是 ADR-0016 禁止的那条通配）。散文源不在 ⇒ 抛（点名路径）：那说明打包器少了
    一半输入，不能悄悄渲染出一份没有简介的 SKILL。
    """
    try:
        with io.open(PROSE_PATH, encoding="utf-8", newline="") as handle:
            body = handle.read()
    except OSError as exc:
        raise ValueError("the prose source of the skill is not there (%s): %s" % (PROSE_PATH, exc))
    return body.splitlines()


def is_heading(line):
    """这一行是不是文档里的一节标题。"""
    return str(line).startswith(tuple(DOC_HEADING_PREFIXES))


def heading_depth(line):
    """那一行标题有几层：`### ` -> 3，`## ` -> 2；不是标题 -> None。

    层级只用来算一节到哪儿为止（见 doc_sections）：`## ` 那一节覆盖它自己那一段，含它下面那些
    `### ` 小节。
    """
    if line.startswith(api_doc.API_DOC_SECTION_PREFIX):
        return 3
    if line.startswith(api_doc.API_DOC_GROUP_PREFIX):
        return 2
    return None


def doc_sections(doc_text):
    """文档里的每一节 -> [(标题, 首行, 末行)]（1 基、闭区间；顺序 = 文档里的顺序）。

    末行 = 下一个**同级或更高级**标题之前的**最后一个非空行**（于是区间不含尾部空行）。这一条层级规则
    是会话命令那一族需要的：`## Session commands` 那一行给出的区间要覆盖它下面那些逐条小节
    （不然按那一行读回来只有一段导语），而每一条 `### <命令名>` 自己那一行仍然只覆盖它自己那几行
    —— 会话命令那一族因此与算子那一族一个形状：一族一行、一族里每条各一行。
    """
    lines = doc_text.splitlines()
    heads = [(index, heading_depth(line)) for index, line in enumerate(lines) if is_heading(line)]
    sections = []
    for position, (start, depth) in enumerate(heads):
        stop = len(lines)
        for later, later_depth in heads[position + 1:]:
            if later_depth <= depth:
                stop = later
                break
        end = stop - 1
        while end > start and not lines[end].strip():
            end -= 1
        sections.append((lines[start], start + 1, end + 1))
    return sections


def doc_section_groups(doc_text):
    """`doc_sections()` 每一节所属的组（**逐项对齐**：与它同一份扫描、同一个 is_heading）。

    组 = 那一节上面最近的一个 `## ` 标题；`## ` 那一节自己就是它这一组的组名。为什么需要它：
    `### dump_bones` 这个名字两处都用（`## Operators` 之下一节、`## Session commands` 之下一节），
    所以"这一节的那一句摘要从哪儿取"只能按组分辨，不能只按标题字符串查表。
    """
    groups = []
    group = ""
    for line in doc_text.splitlines():
        if line.startswith(api_doc.API_DOC_GROUP_PREFIX):
            group = line
        if is_heading(line):
            groups.append(group)
    return groups


def export_sections(payload):
    """出口**经那一个渲染器**会产出的那些标题（顺序 = 文档里的顺序）。

    这里刻意不手抄一份"文档有哪几节"：那份知识住在 api_doc 的渲染里，这一份只是把它读回来。
    """
    return [line for line in api_doc.api_doc_lines(payload) if is_heading(line)]


def _one_line(text):
    """一句话摘要折成一行（与文档那一侧表格单元的换行折叠同一条规则：CRLF / LF / CR 都换成空格）。"""
    return (str(text).replace(chr(13) + chr(10), " ").replace(chr(10), " ")
            .replace(chr(13), " "))


def section_summary(payload, heading, group):
    """那一节索引行上的那一句话；heading 在 group 这一组里（group = 它上面最近的那个 `## ` 标题）。

    **按组**取：算子那一节读出口 `operators` 里那一条的 `summary`，会话命令那一节读出口
    `session` 里那一条的 `summary`（都不是另写一句：判据拿它与文档里显示的那一句逐字比）。
    `### dump_bones` 这个名字两处都用，所以这里必须收组 —— 只按标题查表的话，命令那一节会取到
    算子那一句，而判据（skill_doc_problems）读的是"文档那一组自己显示的那一句"，立刻红。
    固定那五节读 FIXED_SECTION_SUMMARIES。三边都不是 ⇒ 抛并点名那个标题与那一组：文档新长出来一节时，
    它必须先在这个生成器里说清自己是什么，不能悄悄少一句话。
    """
    for known, sentence in FIXED_SECTION_SUMMARIES:
        if heading == known:
            return sentence
    prefix = api_doc.API_DOC_SECTION_PREFIX
    name = heading[len(prefix):] if heading.startswith(prefix) else ""
    if name and group == api_doc.API_DOC_SESSION_HEADING:
        for entry in api_doc.session_commands(payload):
            if str(entry.get("name", "")) == name:
                return _one_line(entry.get("summary", ""))
    elif name and group == api_doc.API_DOC_OPERATORS_HEADING:
        for entry in api_doc.visible_operators(payload):
            if str(entry.get("name", "")) == name:
                return _one_line(entry.get("summary", ""))
    raise ValueError("the skill has no one-line summary for the section %r under %r: a session-command section "
                     "and an operator section each take it from the machine-readable export and the fixed "
                     "sections take it from this generator; that heading is none of them, so its index line "
                     "cannot be rendered" % (heading, group))


def pointer_lines(payload, doc_text):
    """指向文档每一节的那些行（一行一节：区间 + 那一节的一句话摘要）。行号是对着 doc_text 数出来的。

    组与区间由**同一份文档**给出（doc_section_groups 与 doc_sections 逐项对齐），所以"这一节是哪
    一组"与"这一节的区间"读的是同一行。
    """
    sections = doc_sections(doc_text)
    groups = doc_section_groups(doc_text)
    if len(sections) != len(groups):
        raise ValueError("the document was split into %d sections and %d groups: that cannot be counted"
                         % (len(sections), len(groups)))
    return [SKILL_POINTER_PREFIX + heading + SKILL_POINTER_MIDDLE + "%d-%d" % (start, end)
            + SKILL_POINTER_SUMMARY_SEP + section_summary(payload, heading, group)
            for (heading, start, end), group in zip(sections, groups)]


def skill_doc_lines(payload, doc_text):
    """整份 SKILL 的每一行：散文源 + 空行 + 指针行。"""
    out = list(prose_lines())
    while out and not out[-1].strip():
        out.pop()
    out.append("")
    out += pointer_lines(payload, doc_text)
    return out


def skill_doc_text(payload, doc_text):
    """整份 SKILL 的文本（恒为 LF、末尾一个换行）。"""
    return chr(10).join(skill_doc_lines(payload, doc_text)) + chr(10)


def _pointer_pattern():
    return (re.compile("^" + re.escape(SKILL_POINTER_PREFIX) + "(?P<heading>.+?)"
                       + re.escape(SKILL_POINTER_MIDDLE) + "(?P<start>[0-9]+)-(?P<end>[0-9]+)"
                       + re.escape(SKILL_POINTER_SUMMARY_SEP) + "(?P<summary>.*)$"))


def skill_pointers(skill_text):
    """SKILL 里那些指针行 -> [(标题, 首行, 末行, 摘要)]；一行像指针却不是那个形状就抛（点名那一行）。

    这是**判据那一侧**的读法，与 pointer_lines() 的写法共用上面那组常量：两处各写一份的话，
    "渲染出来的指针判据自己读不懂"就会变成"没判据"，而不是红。
    """
    pattern = _pointer_pattern()
    found = []
    for number, line in enumerate(skill_text.splitlines(), 1):
        stripped = line.strip()
        if not stripped.startswith(SKILL_POINTER_PREFIX):
            continue
        match = pattern.match(stripped)
        if match is None:
            raise ValueError("line %d of the skill is not \"%s<heading>%s<first>-<last>%s<summary>\": %r"
                             % (number, SKILL_POINTER_PREFIX, SKILL_POINTER_MIDDLE,
                                SKILL_POINTER_SUMMARY_SEP, line))
        found.append((match.group("heading"), int(match.group("start")), int(match.group("end")),
                      match.group("summary")))
    return found


def skill_header(skill_text):
    """frontmatter 那两格 -> (name, description)；缺哪一格就是空串。"""
    lines = skill_text.splitlines()
    name = description = ""
    if not lines or lines[0].strip() != SKILL_FRONTMATTER:
        return name, description
    for line in lines[1:]:
        if line.strip() == SKILL_FRONTMATTER:
            break
        stripped = line.strip()
        if stripped.startswith(SKILL_NAME_KEY) and not name:
            name = stripped[len(SKILL_NAME_KEY):].strip()
        elif stripped.startswith(SKILL_DESCRIPTION_KEY) and not description:
            description = stripped[len(SKILL_DESCRIPTION_KEY):].strip()
    return name, description


def _header_problems(skill_text):
    """name / description 头：harness 的目录里显示的就是这两格。"""
    name, description = skill_header(skill_text)
    problems = []
    if not name:
        problems.append("skill-header: the skill carries no \"%s <name>\" line in its frontmatter"
                         " (that is the name a harness directory shows)" % SKILL_NAME_KEY)
    if not description:
        problems.append("skill-header: the skill carries no \"%s <one sentence>\" line in its"
                         " frontmatter (that is the sentence a harness directory shows)"
                         % SKILL_DESCRIPTION_KEY)
    return problems


def _table_problems(skill_text):
    """SKILL 不许长出第二份表：那两张表只住在那份文档里。"""
    lines = skill_text.splitlines()
    rows = [number for number, line in enumerate(lines, 1) if line.strip().startswith("|")]
    problems = []
    if rows:
        problems.append("skill-table: line %d of the skill is a table row (%r): the tables (what each"
                         " operator and each session command takes) live in the one document, the skill only"
                         " points at it"
                         % (rows[0], lines[rows[0] - 1].strip()[:60]))
    for header in api_doc.TABLE_HEADERS:
        if header in lines:
            problems.append("skill-table: the skill repeats the table header %r: that table belongs to %s"
                             % (header, api_doc.API_DOC_PATH))
    return problems


def _pointer_problems(payload, doc_text, skill_text):
    """指针：名字双向、落点、区间数 == 节数，逐节那一句摘要按**组**取自文档自己。

    为什么按组：`### dump_bones` 这个名字**两处都用**（`## Operators` 之下一节、`## Session
    commands` 之下一节），所以一节的身份不能是那个标题字符串 —— 那样两节会读成一节，"这一组取错了
    摘要"也永远判不出来。一节的身份是（组，标题，它自己那一段区间）：同名的节可以有两节，判据按文档
    顺序一节一节对过去，区间也逐个对。
    """
    sections = doc_sections(doc_text)
    groups = doc_section_groups(doc_text)
    wanted = export_sections(payload)
    problems = []
    doc_count = collections.Counter(heading for heading, _start, _end in sections)
    want_count = collections.Counter(wanted)
    #   两个方向都判"次数"（不只"名字在不在"）：同名节真的会有两节，按集合判会漏掉一个。
    counted = collections.Counter()
    for heading, start, _end in sections:
        counted[heading] += 1
        if counted[heading] > want_count[heading]:
            problems.append("skill-document-section: %s line %d is the heading %r, which the export of this"
                             " binary does not render as a section" % (api_doc.API_DOC_PATH, start, heading))
    counted = collections.Counter()
    for heading in wanted:
        counted[heading] += 1
        if counted[heading] > doc_count[heading]:
            problems.append("skill-document-section: the export of this binary renders the section %r and %s"
                             " has no heading with that text" % (heading, api_doc.API_DOC_PATH))
    try:
        found = skill_pointers(skill_text)
    except ValueError as exc:
        return problems + ["skill-pointer-shape: %s" % exc]
    pointer_count = collections.Counter(heading for heading, _start, _end, _summary in found)
    for heading in sorted(set(pointer_count) - set(want_count)):
        problems.append("skill-name-not-exported: the skill names %r, which the machine-readable export of"
                         " this binary does not report as a section (the skill may only name what that"
                         " export reports)" % heading)
    for heading in sorted(set(want_count) - set(pointer_count)):
        problems.append("skill-name-missing: the export of this binary renders the section %r and the skill"
                         " does not name it (every section has to be pointed at)" % heading)
    for heading in sorted(set(pointer_count) & set(want_count)):
        if pointer_count[heading] > want_count[heading]:
            problems.append("skill-pointer-duplicate: the skill points at %r %d times and that export renders"
                             " it %d time(s) (one line per section)"
                             % (heading, pointer_count[heading], want_count[heading]))
    for heading in sorted(set(pointer_count) - set(doc_count)):
        problems.append("skill-pointer-section: the skill points at %r and %s has no section with that"
                         " heading (that pointer lands nowhere)" % (heading, api_doc.API_DOC_PATH))
    occurrences = {}
    for heading, start, end in sections:
        occurrences.setdefault(heading, []).append((start, end))
    group_of = {}
    for (heading, start, end), group in zip(sections, groups):
        group_of.setdefault((heading, start, end), group)
    taken = collections.Counter()
    doc_lines = doc_text.splitlines()
    #   文档自己显示的那几句：按**组**解析（算子那一组一份读法、会话命令那一组另一份读法）。
    shown_operators = api_doc.api_doc_sections(doc_text)
    shown_sessions = api_doc.api_doc_session_rows(doc_text) or {}
    for heading, start, end, summary in found:
        queue = occurrences.get(heading)
        if not queue or taken[heading] >= len(queue):
            continue
        expected_start, expected_end = queue[taken[heading]]
        taken[heading] += 1
        if start != expected_start:
            landed = doc_lines[start - 1] if 1 <= start <= len(doc_lines) else "(past the end of the document)"
            problems.append("skill-pointer-landing: the skill says %r starts on line %d of %s and that line"
                             " holds %r; the range has to start on that section's own heading (line %d)"
                             % (heading, start, api_doc.API_DOC_PATH, landed, expected_start))
            continue
        if end != expected_end:
            problems.append("skill-pointer-range: the skill says %r ends on line %d and that section really"
                             " ends on line %d" % (heading, end, expected_end))
            continue
        #   一句话摘要：那一节在文档里**自己显示**的那一句（不从出口另取一份 —— 那就成了"两份文档互相
        #   对账"）。取哪一块**按组**：算子那一组读算子那一份解析，会话命令那一组读会话那一份解析。
        #   固定那五节在文档里没有可解析的 summary，那一句写死在生成器里（见 FIXED_SECTION_SUMMARIES）。
        group = group_of[(heading, start, end)]
        name = (heading[len(api_doc.API_DOC_SECTION_PREFIX):]
                if heading.startswith(api_doc.API_DOC_SECTION_PREFIX) else "")
        shown = None
        if name and group == api_doc.API_DOC_OPERATORS_HEADING:
            section = shown_operators.get(name)
            shown = section["summary"] if section else None
        elif name and group == api_doc.API_DOC_SESSION_HEADING:
            section = shown_sessions.get(name)
            shown = section["summary"] if section else None
        if shown is None:
            continue
        if summary != shown:
            problems.append("skill-summary-drift: the skill says the section %r under %r is %r and %s shows"
                             " %r for that section (the sentence has to be the one the document itself"
                             " renders)" % (heading, group, summary, api_doc.API_DOC_PATH, shown))
    if len(found) != len(sections):
        problems.append("skill-pointer-count: the skill points at %d sections and the document has %d"
                         " (one line per section)" % (len(found), len(sections)))
    return problems


def skill_doc_problems(payload, doc_text, skill_text):
    """SKILL == 那份文档 == 那个出口（指针双向）。-> [点名的行]（空 = 一致）。

    每一条都说清判了什么 / 期望 / 实际。这里**没有**"两份文档互相对账"那样的东西：两份是同一次渲染
    的两个产物；判的是**指针**，以及那一节集合与出口**经那一个渲染器**产出的集合是否同一个。
    """
    problems = _header_problems(skill_text)
    problems += _table_problems(skill_text)
    problems += _pointer_problems(payload, doc_text, skill_text)
    return problems


if __name__ == "__main__":
    import json
    import sys

    payload = json.load(io.open(sys.argv[1], encoding="utf-8"))
    sys.stdout.write(skill_doc_text(payload, api_doc.api_doc_text(payload)))
