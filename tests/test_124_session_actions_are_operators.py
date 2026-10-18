#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会话上的动作成为算子：**同一份实现**，两个面各说自己的名字（票 03）。

判的是行为与集合，不判措辞：

* **声明的算子面真的在注册表里**：算子层那一张声明表（每个有算子面的行）与随包那个二进制的
  机读出口逐行对账（名字 / 一句人话 / 参数表 / 上下文那几位，两向）。表里空着算子面的行必须
  **声明出来**为什么空着（撞名那一条就写在表里）—— 照表注册会把那一行静默丢掉，而本仓最不能
  接受的就是那种失败。
* **一个脚本用算子入口调一条会话动作**，答案里那份数据可以直接下标（它刚擦到的那一帧）；同一
  次执行里旧面读到的是同一帧（两条面共用**一份**实现）。
* **一封控制端口请求调同一条动作**：答案里同时有文本结论与那份数据；同一个参数组合在
  **execute** 那条路上是"这个前端没有这条入口"（rc=3），在 invoke 那条路上真的落到会话上。
* **点名要窗口的那几条**在**没有真窗口**的前端上按具名拒绝（rc=2）结束，且**什么都没做**
  （会话那一格计数与那份状态都不动）—— 同一个前端里另一条动作照样跑得过（控制组）。
* **"需要什么上下文"只写在一处**：表里那一列与机读出口报的那几位是同一个值；旧的那份第二份名单
  （按命令名比出来的 makes_the_session）在 src/ 里不再存在，而"两个造会话的名字写在同一行"这种写法也
  不会再出现。反证：把任一格弄坏 ⇒ 必须红并点名是哪一行 / 哪一处。
* **这张表只收会话上的事**：要真窗口的那两条（截图与窗口读数）不再住在这里 —— 它们由界面层自己那份
  算子清单声明，哪一版程序有它们由链接决定（判它们的是 tests/test_135 / test_137 / test_84 那一族）。

为什么"只写一处"那条判据是**行为 + 结构**两条腿而不是单纯的一句源码扫描：那个决定是一个
**值**（这一行要什么上下文），而执行器那一侧本来就该逐个点名每一条命令（分派就是那样写的），
所以按字节找一个"第二份名单"的针会把分派也扎中 —— 它扎不出真假。能判的是：这一列与出口报的
那几位对得上，而且三种行（造会话 / 要现成会话 / 要真窗口）在真前端上给出的结论就是这一列说的
那一个。

**两个来源，各一份读法。**
* 表内私有列（这一行属于哪一类 / 要什么上下文 / 造不造会话 / 有没有算子面 /
  这一行的面有几条路）**不住在任何产品出口里**，只能读那份声明表的源码文本 —— 那个读法就是本模块的
  `parse_rows`，全仓**只有这一处**（别处要用就 import 它，见 tests/test_141_the_sources_say_it 那条
  集合判据）。它也是唯一一个带着 `src/session/session_decls.cpp` 这个路径的地方。
* 算子面那几列（名字 / 一句人话 / 参数表里逐参数的名字、必填、路、类型、闭集取值 / 这条算子的路 /
  上下文那几位）**只写在产品的注册表里**，判据问的是产品自己的机读出口（唯一的取数口：
  tests/api_json_support.api_json_payload）。

下面那几条对账就是"声明"与"产品报的"之间的等号：两个来源各读一次，所以一条对账照样判得动
（两边都从同一个地方读出来，那条等号就永远成立 —— 它什么都没判）。
"""
# WINDOW-MODULE: 本模块起窗口进程（**三次**），所以它在 tests/window_ledger.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算：一次是脚本入口（mmdm_gui python --script），
#   一次是一台离屏控制端口（它一个窗口承载 run_operator 那条动作与那两条具名拒绝），
#   还有一次是窗口那个程序自己的机读出口（mmdm_gui --api-json：那一版的算子表只在它里面读得到，
#   与命令行那一版相差的正好是界面层自己那几条）。
import copy
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_59_window_wiring import gui_environment  # noqa: E402
from test_92_control_port import Port              # noqa: E402 —— 控制端口那条缝的客户端只有这一份
from api_json_support import api_json_payload      # noqa: E402 —— 机读出口那个取数口只有那一处
import tmp_root                                    # noqa: E402

import shutil                                      # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t124-session-actions")
#: 那一族名字的**唯一**声明表（算子层）。判据从它读出每一行：名字（就是算子面那一条的名字）/ 参数 /
#: 上下文那一列 / "没有算子面"那一格写的话。
TABLE = os.path.join(ROOT, "src", "session", "session_decls.cpp")
SCRIPT_ENTRY = "python"

#: 表里那一列 -> 交互上下文那几位（机读出口报的就是这几位）。表里只有那两个取值：要真窗口的那些行
#: 不住在这里（它们的上下文位由界面层那份算子清单自己说，见 operators/interface_layer_operators.h）。
BITS_OF_CONTEXT = {"None": ["window"], "Session": ["window", "session"]}
#: 造会话的那四行：旧的那份第二名单（makes_the_session）就是按这几个名字比出来的。
CREATING_NAMES = ("new_project", "open_model", "open_motion", "open_project")
#: 旧那份名单在 src/ 里留下的名字：它必须整个消失（那是本票要消灭的第二处声明）。
SECOND_LIST_MARK = "makes_the_session"
#: 一行那个算子面能有的两种形状（声明里最后一格就是这两个符号之一；**只有两条路那些行**才写出来，
#: 其余的行是那一个默认：只有交互那一半）。
FACE_KINDS = ("SessionDeclFaceKind::Interactive", "SessionDeclFaceKind::TwoWays")
#: 行末那一格是这一行的实现（那一对"跑什么 / 会不会被拒"的符号名）：表里每一行都写着它，于是
#: "有哪几条会话操作"只剩这一处（加一行不填实现 = C++ 那边编不过，这一条判据读的就是那一格在不在）。
IMPLEMENTATION_SUFFIX = "Row"
#: 参数那一格里"哪一条路会履行它"那几个符号（按位或；判据按它们把"两条路各收哪些参数"读出来）。
#: 它们是**算子层**那一份位集的三个位（src/operators/registry.h）—— 表里那一列的类型就是那个 Ways，
#: 翻译器把它原样搬进算子参数表，所以这里读的符号与产品里是同一份（不是这一族自己的第二套）。
ON_THE_SESSION_WAY = "kWayInvoke"
ON_THE_HEADLESS_WAY = "kWayExecute"
AS_A_PIN_ON_THE_SESSION_WAY = "kAsAPinOnTheSessionWay"
WAY_TOKENS = (ON_THE_SESSION_WAY, ON_THE_HEADLESS_WAY, AS_A_PIN_ON_THE_SESSION_WAY)
SOURCE_SUFFIXES = (".cpp", ".h")
#: 表里那一格说明可以写成一个字面量，也可以写成一个只有一份的符号（那份说明的正文在表上面）。
#: 读那个符号的正文就是**这一个**正则（表上面那份只有一份的说明），别处不再解析这一段。
CONST_TEXT = re.compile(r'const char\* const (?P<name>[a-zA-Z0-9_]+) =\s*(?P<body>(?:"(?:[^"\\]|\\.)*"\s*)+);')
#: 这一行的面有几条路（声明表最后一格）-> 机读出口按路报的那几个名字（出口的次序定死：execute 在前）。
WAYS_OF_FACE_KIND = {"SessionDeclFaceKind::Interactive": ["invoke"],
                     "SessionDeclFaceKind::TwoWays": ["execute", "invoke"]}
#: 参数那一格那几个符号 -> 出口报的那个路名（"只是在会话那条路上是一根钉子"那一位，出口报成 invoke）。
WAY_OF_PARAM_PATH = {ON_THE_SESSION_WAY: "invoke", ON_THE_HEADLESS_WAY: "execute",
                     AS_A_PIN_ON_THE_SESSION_WAY: "invoke"}
#: 那两格路名的定序（出口按它排：execute 在前）。
WAY_ORDER = ("execute", "invoke")

DRIVE = r'''
import mmdm

answer = mmdm.invoke_operator('set_frame', frame='5')
print('RAN', answer['ok'])
print('DATA_FRAME', answer['data']['frame'])
print('DATA_SURFACE', answer['data']['surface'])
print('TEXT', answer['log'][0][:60])
print('OLD_FACE_FRAME', mmdm.invoke_operator("state")["data"]['frame'])
print('ACCOUNT_BEFORE', mmdm.invoke_operator("state")["data"]['account_lines'])
for name, params in (('window', {}), ('screenshot', {'path': 'only-if-real-window.png'})):
    try:
        mmdm.invoke_operator(name, **params)
        print('NOT_REFUSED', name)
    except mmdm.ContextRefusedError as exc:
        print('REFUSED', name, exc.exit_code)
    except BaseException as exc:
        print('OTHER', name, type(exc).__name__)
print('ACCOUNT_AFTER', mmdm.invoke_operator("state")["data"]['account_lines'])
print('FRAME_AFTER', mmdm.invoke_operator("state")["data"]['frame'])
'''


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def fields_of(stdout):
    """把脚本打出来的 KEY VALUE 行收成 {KEY: [值...]}（值保持字符串，判据自己转）。"""
    found = {}
    for line in (stdout or "").splitlines():
        key, sep, value = line.partition(" ")
        if sep and key.isupper():
            found.setdefault(key, []).append(value.strip())
    return found


def source_files(root):
    found = []
    for base, _dirs, names in os.walk(os.path.join(root, "src")):
        for name in names:
            if name.endswith(SOURCE_SUFFIXES):
                found.append(os.path.join(base, name))
    return sorted(found)


# ---- 声明表那一侧：从源码里读（与机读出口两向对账，所以"解析器跳过一行"会红） ----

#: 表里一行起头那一格：名字后面**紧跟**着参数那一组（参数表里那些格子后面跟的是一个字面量，
#: 所以这一条把它们排除在外；缩进深浅只是写字的习惯，不靠它分辨行）。
ROW_START = re.compile(r'^\s*\{"(?P<name>[a-z][a-z0-9_]*)",\s*\{', re.M)
TABLE_BEGIN = "const std::vector<SessionDecl>& session_decls()"
#: 表的结尾（那一行收花括号 + 紧跟的 return）：解析面到这里为止 —— 再往下的代码不是表。
TABLE_END = "};\n    return table;"


def declaration_text():
    """那份声明表的源码正文。

    **这是全仓唯一一个打开 src/session/session_decls.cpp 的地方**：别的判据要用这份文本（反证要在
    一份副本上弄坏一格）就从这里取，不再自己读一遍 —— 这条纪律由 tests/test_141_the_sources_say_it
    的集合判据钉住（那一处只许有一个模块）。
    """
    return read(TABLE)


def table_block(text=None, path=TABLE):
    body = read(path) if text is None else text
    if TABLE_BEGIN not in body:
        raise AssertionError("%s no longer holds %s (the declaration table moved again?)"
                             % (path, TABLE_BEGIN))
    return body.split(TABLE_BEGIN, 1)[1].split(TABLE_END, 1)[0]


def scan_row(text):
    """一行的顶层记号：字符串 / 标识符（含 A::B）/ {} 分组。-> list"""
    tokens = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            i += 1
            body = ""
            while i < n and text[i] != '"':
                if text[i] == "\\":
                    i += 1
                    body += text[i] if i < n else ""
                else:
                    body += text[i]
                i += 1
            i += 1
            tokens.append(("string", body))
            continue
        if c == "{":
            depth = 0
            start = i
            while i < n:
                if text[i] == "{":
                    depth += 1
                elif text[i] == "}":
                    depth -= 1
                    if depth == 0:
                        i += 1
                        break
                i += 1
            tokens.append(("group", text[start:i]))
            continue
        match = re.match(r"[A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)*", text[i:])
        if match:
            tokens.append(("word", match.group(0)))
            i += len(match.group(0))
            continue
        i += 1
    return tokens


def braced_row(raw, name):
    """一行的**正文**：最外层那对花括号是列表的语法，不是这一行的记号。

    行与行之间的注释属于那个邻居，所以这里按括号配对取到这一行自己的右花括号为止；取完只许剩下
    空白、那个逗号与注释（别的东西出现 = 这一行被切坏了，不是这一行写得不一样）。
    """
    start = raw.index("{")
    depth = 0
    i = start
    while i < len(raw):
        if raw[i] == '"':
            i += 1
            while i < len(raw) and raw[i] != '"':
                i += 2 if raw[i] == "\\" else 1
            i += 1
            continue
        if raw[i] == "{":
            depth += 1
        elif raw[i] == "}":
            depth -= 1
            if depth == 0:
                #   剩下的东西里（**注释不算**：注释里可以提到任何名字）不许出现另一行的形状：出现
                #   就说明这一行的括号没配上 ⇒ 报错，而不是静默把下一行读进这一行。
                code = "\n".join(line.split("//", 1)[0] for line in raw[i + 1:].split("\n"))
                for shape in ('{"', "SessionDeclKind::", "SessionDeclContext::",
                              "SessionDeclRequirement::"):
                    if shape in code:
                        raise AssertionError("the row %r swallowed what comes after it (%r is in the rest)"
                                             % (name, shape))
                return raw[start + 1:i]
        i += 1
    raise AssertionError("the row %r has no closing brace (the declaration table is not readable)" % name)

def constant_text(body):
    """一段**相邻字面量**拼起来的正文（C++ 里相邻的两段是同一个字符串）。"""
    return "".join(value for kind, value in scan_row(body) if kind == "string")


def constant_notes(body):
    """表上面那几份"只有一份的说明"：{符号: 正文}（读它们的就是 CONST_TEXT 那一个正则）。"""
    return dict((match.group("name"), constant_text(match.group("body")))
                for match in CONST_TEXT.finditer(body))


def parse_rows(text=None):
    """声明表的每一行 -> [{name, params, doc, kind, context, creates, face_note, face, face_kind, facets}]。

    **这是那份源码文本的唯一读法**：它交出表自己的格子 —— 名字 / 参数那一组 / 一句人话 / 那一类 /
    上下文 / 造不造会话 / **没有算子面那一格写的话** / **这一行的面有几条路**。记号的
    **顺序**就是声明表的形状，所以"少写一格"在这里就会红，而不是静默读少一样；读出来的行数与表里那
    一类的个数对不上也红（**解析器跳过一行**不许变成一次照绿的读数）。

    算子面那几列（逐参数的名字、必填、路、类型、闭集取值 / 这条算子的路 / 上下文那几位）这里只交出
    **声明那一侧**：对账的另一侧是产品自己的机读出口（tests/api_json_support.api_json_payload），
    两边的等号在 face_problems / requirement_problems / param_ways_problems 里。

    名字那一格就是这条算子面**唯一**的叫法（票 08 之后表里没有第二个名字了）：face 是这一行
    **有算子面时的名字**（没有算子面 = 空串），face_note 是"为什么没有"那句话（空 = 有算子面）——
    写成符号的那一份读到这里就是那句正文（那份正文在表上面只有一处，读它的是 CONST_TEXT）。
    这两个键是这一支与别的读表的人（tests/test_122 / 125 / 126 / 131 / 135 / 137 / 141）之间的接口。
    facets = 参数那一组里逐参数的格（名字 / 必填 / 哪条路会履行它），也是按位置读的。
    """
    rows = []
    body = read(TABLE) if text is None else text
    block = table_block(body)
    notes = constant_notes(body)
    matches = list(ROW_START.finditer(block))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(block)
        inside = braced_row(block[match.start():end], match.group("name"))
        tokens = scan_row(inside)
        groups = [(kind, value) for kind, value in tokens if kind == "group"]
        strings = [value for kind, value in tokens if kind == "string"]
        words = [value for kind, value in tokens if kind == "word"]
        if len(groups) != 1 or len(strings) < 2 or len(words) < 3 or len(tokens) < 6:
            raise AssertionError("the row %r is not the declared shape (strings=%r words=%r groups=%d)"
                                 % (match.group("name"), strings, words, len(groups)))
        #   参数那一组之后**逐个**读：一句人话（相邻的字面量在 C++ 里是拼起来的，所以它可能由好几段
        #   组成）、那一类、上下文、造不造会话、**没有算子面那一格写的话**（一个字面量，或者表上面
        #   那份只有一份的说明符号）。最后四格的位置是固定的（这张表没有"要不要宿主能力"那一列了：
        #   要真窗口的行根本不住这里）。
        group_at = [position for position, item in enumerate(tokens) if item[0] == "group"][0]
        tail = tokens[group_at + 1:]
        #   行末那一格是这一行的**实现**（一个符号：那一对"跑什么 / 会不会被拒"）。它必须写 ——
        #   少写一格 C++ 那边编不过，而这里也判一遍（"有哪几条会话操作"只有这一处表与它自己的实现）。
        impl = ""
        cells = list(tail)
        if cells and cells[-1][0] == "word" and cells[-1][1].endswith(IMPLEMENTATION_SUFFIX):
            impl = cells.pop()[1].split("::")[-1]
        if not impl:
            raise AssertionError("the row %r declares no implementation cell as its last cell (%r)"
                                 % (match.group("name"), [item[1] for item in tail]))
        #   再往前那一格（这一行的面有几条路）必须写出来：两个符号之一。
        face_kind = FACE_KINDS[0]
        if cells and cells[-1][0] == "word" and cells[-1][1].startswith("SessionDeclFaceKind::"):
            face_kind = cells.pop()[1]
        if len(cells) < 4 or cells[-1][0] not in ("string", "word") \
                or cells[-2][0] != "word" or cells[-3][0] != "word" or cells[-4][0] != "word":
            raise AssertionError("the row %r does not declare the cells in order (%r)"
                                 % (match.group("name"), [item[0] for item in tail]))
        if face_kind not in FACE_KINDS:
            raise AssertionError("the row %r declares the last cell as %r, which is not one of the two "
                                 "shapes a face can have (%r)"
                                 % (match.group("name"), face_kind, sorted(FACE_KINDS)))
        if any(item[0] != "string" for item in cells[:-4]):
            raise AssertionError("the row %r does not start with one sentence (%r)"
                                 % (match.group("name"), [item[0] for item in tail]))
        doc = "".join(item[1] for item in cells[:-4])
        #   那一格的话：字面量就是它自己，一个符号就是表上面那份只有一份的说明 —— 读不出这个符号
        #   的正文时**红**（"说不清为什么没有算子面"不许变成一次安静的读少）。
        note_cell = cells[-1]
        note = note_cell[1] if note_cell[0] == "string" else notes.get(note_cell[1])
        if note is None:
            raise AssertionError("the row %r says why it has no operator face with the symbol %r, and this"
                                 " table's text declares no such constant (%r)"
                                 % (match.group("name"), note_cell[1], sorted(notes)))
        kinds = [word for word in words if word.startswith("SessionDeclKind::")]
        contexts = [word for word in words if word.startswith("SessionDeclContext::")]
        bools = [word for word in words if word in ("true", "false")]
        if len(kinds) != 1 or len(contexts) != 1 or len(bools) != 1:
            raise AssertionError("the row %r does not declare exactly one kind / context / "
                                 "creates-the-session cell (kinds=%r contexts=%r bools=%r)"
                                 % (match.group("name"), kinds, contexts, bools))
        rows.append({
            "name": strings[0],
            "params": groups[0][1],
            "doc": doc,
            "kind": kinds[0].split("::", 1)[1],
            "context": contexts[0].split("::", 1)[1],
            "creates": bools[0] == "true",
            "face_note": note,
            "face": "" if note.strip() else strings[0],
            "face_kind": face_kind,
            "impl": impl,
            "facets": param_cells(groups[0][1]),
        })
    #   跳行必须红：每一行恰好写一个"这一行属于哪一类"的符号，所以读出来的行数就是它的个数。
    kinds_in_the_table = block.count("SessionDeclKind::")
    if len(rows) != kinds_in_the_table:
        raise AssertionError("%d row(s) were read out of a table that declares %d kind cell(s): the parser"
                             " is skipping rows (a row whose first cells are not a quoted name followed by a"
                             " brace group is never read as a row)"
                             % (len(rows), kinds_in_the_table))
    return rows


def braced_blocks(group):
    """那一组**里面**每一个花括号块（参数那一组是 {{...},{...}}；最外层那对是列表的语法）。

    括号配对要跳过字符串与注释（一句说明里可以有花括号、也可以有引号），与 braced_row 同一套读法。
    """
    body = group.strip()
    if not (body.startswith("{") and body.endswith("}")):
        raise AssertionError("the parameter group is not a braced list: %r" % group[:60])

    def skip_string(text, i):
        i += 1
        while i < len(text) and text[i] != '"':
            i += 2 if text[i] == "\\" else 1
        return i + 1

    def skip_comment(text, i):
        end = text.find("\n", i)
        return len(text) if end < 0 else end

    inner = body[1:-1]
    blocks = []
    i = 0
    while i < len(inner):
        if inner[i] == '"':
            i = skip_string(inner, i)
            continue
        if inner.startswith("//", i):
            i = skip_comment(inner, i)
            continue
        if inner[i] != "{":
            i += 1
            continue
        depth = 0
        start = i
        while i < len(inner):
            if inner[i] == '"':
                i = skip_string(inner, i)
                continue
            if inner.startswith("//", i):
                i = skip_comment(inner, i)
                continue
            if inner[i] == "{":
                depth += 1
            elif inner[i] == "}":
                depth -= 1
                if depth == 0:
                    i += 1
                    break
            i += 1
        blocks.append(inner[start:i])
    return blocks


def param_cells(group):
    """参数那一组里逐参数的格 -> [{name, help, values, session_values, required, paths, spelled}]。

    参数的形状（按位置）：名字 / 一句说明 / **命令行**那条路的闭集 / **交互**那条路的闭集 /
    两条路都必填 / 哪一条路会履行它（按位或那几个符号）/ 这个参数收的那一类值（最后一个符号）。
    中间那三格可以省（省了就是声明表默认的那一份：同一个闭集 / 两条路都要 / 只有交互那条路），
    而**一个名字两条路那些行必须逐格写出来**（见 two_path_problems）：那几行的"哪条路需要谁"就是
    这一票要判的东西，"少写一格"不许在那里变成"默认值恰好也算过"。类型那一格则**必须写**（它是
    这里第一个"没有默认值"的格子）。spelled = 那中间三格写出来了没有。
    """
    out = []
    for raw in braced_blocks(group):
        #   那个块自己的外层花括号是列表的语法（同一个约定：braced_row 取的是行的正文）。
        tokens = scan_row(raw[1:-1])
        strings = [value for kind, value in tokens if kind == "string"]
        if not strings:
            raise AssertionError("a parameter of that group carries no name: %r" % raw[:90])
        #   末四格从**后面**往前读：说明那一格是好几段相邻的字面量拼起来的，从前数数不准；而
        #   闭集那一格既可以是字面量也可以是唯一那份符号（digest 的 scope 就是符号），所以只按
        #   记号的样子认那几格，不去猜说明在哪结束。类型那一格是**最后一个**记号，而且必须有：
        #   一个参数没写它收的是哪一类值 = 编译都过不去（那正是这一票要的形状）。
        at = len(tokens) - 1
        if at < 0 or tokens[at][0] != "word" or not tokens[at][1].startswith("ParamType::"):
            raise AssertionError("the parameter %r declares no value type as its last cell (got %r)"
                                 % (strings[0], tokens[at][1] if at >= 0 else None))
        type_name = tokens[at][1]
        at -= 1
        paths = []
        while at >= 0 and tokens[at][0] == "word" and tokens[at][1] in WAY_TOKENS:
            paths.append(tokens[at][1])
            at -= 1
        spelled_required = at >= 0 and tokens[at][0] == "word" and tokens[at][1] in ("true", "false")
        required = tokens[at][1] == "true" if spelled_required else True
        if spelled_required:
            at -= 1
        spelled_session_values = at >= 0 and tokens[at][0] == "string"
        session_values = tokens[at][1] if spelled_session_values else ""
        #   闭集那一格（命令行那条路那一份）：字面量或唯一那份符号都行 —— digest 的 scope 就是符号，
        #   所以这里只认"记号在那儿"，不去猜它是什么。
        values = ""
        if at - 1 >= 0 and tokens[at - 1][0] in ("string", "word"):
            values = tokens[at - 1][1]
        out.append({"name": strings[0], "values": values,
                    "session_values": session_values,
                    "required": required,
                    "paths": sorted(paths) if paths else [ON_THE_SESSION_WAY],
                    "type": type_name,
                    "spelled": bool(paths),
                    "spelled_required": spelled_required,
                    "spelled_session_values": spelled_session_values})
    return out


def param_names(group):
    """那一组里的参数名（顺序）。"""
    return [cell["name"] for cell in param_cells(group)]


# ---- 对账：声明表 × 机读出口 ----
#   取数口只有一处（tests/api_json_support.api_json_payload）：下面这几个函数收的是它交回来的正文，
#   所以反证能对同一份正文做"少报一格"，而产品那一侧一个字节都不动。


def face_problems(rows, payload, operators_seen=None):
    """表里那一行 == 注册表（名字 / 一句人话 / 参数表 / 那几位），两向。

    【票 08 重锚】从前这一行的算子面是表里**第二列**（旧面那套名字），出口那一侧对着的是 `session`
    那一块；那一块与那一列一起没了 ⇒ 这一行的名字就是算子面那一条的名字，出口那一侧是 `operators`。

    表里"没有算子面"那一行必须**声明**为什么（face_note 非空）；它那一行也不许在注册表里冒充成
    "这一行的算子"（那一条要写在表里，而不是让注册表静默留下先注册者）。一个名字两条路那些行另按路
    判一遍（见 two_path_problems）。
    """
    problems = []
    declared = dict((entry["name"], entry) for entry in payload.get("operators") or [])
    for row in rows:
        if not row["face"]:
            if not row["face_note"].strip():
                problems.append("the row %s declares no operator face and does not say why (that silence is"
                                " what turns into a silently dropped registration)" % row["name"])
                continue
            other = declared.get(row["name"])
            if other is not None:
                #   没有算子面那一行：注册表里那个同名算子**不是**这一行的算子面（它是另一个产品）。
                if bool(other.get("answer_carries_data")) or \
                        [p["name"] for p in other.get("params") or []] == param_names(row["params"]):
                    problems.append("the row %s declares no operator face, yet the registry's operator of"
                                    " that name looks like this row's own face (that is not the sort of"
                                    " clash the table declares)" % row["name"])
            continue
        entry = declared.get(row["face"])
        if entry is None:
            problems.append("the row %s declares the operator face %s and the registry does not have it"
                            % (row["name"], row["face"]))
            continue
        if entry.get("summary") != row["doc"]:
            problems.append("the operator %s does not carry its row's one sentence (%r vs %r)"
                            % (row["face"], entry.get("summary"), row["doc"]))
        if [p["name"] for p in entry.get("params") or []] != param_names(row["params"]):
            problems.append("the operator %s does not carry its row's parameters (%r vs %r)"
                            % (row["face"], [p["name"] for p in entry.get("params") or []],
                               param_names(row["params"])))
        #   "这条算子在哪个前端有入口"那一格（出口报的 ways）== 这一行声明的面有几条路：一个名字两条
        #   路那一行报两条，其余的行只报会话那一条。
        wanted_ways = WAYS_OF_FACE_KIND[row["face_kind"]]
        reported_ways = [str(name) for name in entry.get("ways") or []]
        if reported_ways != wanted_ways:
            problems.append("the operator %s reports the ways %r; its row declares %s, which is %r"
                            % (row["face"], reported_ways, row["face_kind"].split("::", 1)[1],
                               wanted_ways))
        if face_requirements_problems(row, entry):
            problems.append(face_requirements_problems(row, entry))
        #   **按路**：一个名字两条路那一行的等号（"同一句话 + 同一张参数表"）在两条路上各要成立 ——
        #   只写着同一个名字不算（那正是"名字在就算"）。
        if row["face_kind"] == "SessionDeclFaceKind::TwoWays":
            problems.extend(two_path_problems(row, entry))
    if operators_seen is not None:
        wanted = sorted(row["face"] for row in rows if row["face"])
        got = sorted(operators_seen)
        if wanted != got:
            problems.append("the faces this criterion read out of the source are not the ones it counted"
                            " in the registry: source=%r registry=%r" % (wanted, got))
    return problems


def param_ways_problems(rows, payload):
    """逐参数那一格：声明里说"哪几条路会履行这个参数" == 出口对那个参数报的那几个路名。

    射程：它判的是**参数那一格的适用域**，逐行逐参数点名。名字对不上的行这里不重复点名（那张表的
    等号由 face_problems 判），"这条算子有哪几条路"由 face_problems 判，上下文那几位由
    requirement_problems 判 —— 四格各一条读法，四条合起来才是"声明与产品报的逐格相同"。
    """
    reported = dict((str(entry.get("name")), entry) for entry in payload.get("operators") or [])
    problems = []
    for row in rows:
        if not row["face"]:
            continue
        entry = reported.get(row["face"])
        if entry is None:
            continue
        names = [str(param.get("name", "")) for param in entry.get("params") or []]
        if names != [cell["name"] for cell in row["facets"]]:
            continue
        for cell, param in zip(row["facets"], entry.get("params") or []):
            wanted = sorted(set(WAY_OF_PARAM_PATH[path] for path in cell["paths"]), key=WAY_ORDER.index)
            got = [str(name) for name in param.get("ways") or []]
            if got != wanted:
                problems.append("the parameter %s of the operator %s reports the ways %r; its row"
                                " declares %r, which is %r"
                                % (cell["name"], row["face"], got, list(cell["paths"]), wanted))
    return problems


def two_path_problems(row, entry):
    """**按路**说那条"一行一面 = 同一句话 + 同一张参数表"的等号（只有"一个名字两条路"那些行）。

    三条，都要真的判得动：
      * 这一行说得出**两条路各收哪些参数**：参数那一格至少有一个参数这一条路收（会履行它，或者在
        这条路上是一根钉子），也至少有一个只有无头那条路收 —— 只写着一个名字（"名字在就算"）红；
      * **同一张表**在两条路上都看得见：注册表那一条报的参数名与"必填"那一格就是这一行声明的
        （逐格；那张表只有声明这一处来源）；
      * 两条路收的东西不同的那一格：这一行把**两条路各一份**取值都写出来（session_values 与 values
        两个字符串都在，且不同）—— "命令行那条路收 csv、交互那条路只写 json"这件事因此是**声明里
        读得出来的**一条读数，不是措辞（出口那一侧报的是命令行那一份，出口不再分路报）。
    """
    problems = []
    facets = row["facets"]
    #   这一行的并集表必须**逐格**写出来（名字两条路都在，而"哪条路需要谁"不许靠默认值恰好也算过）。
    unspelled = [cell["name"] for cell in facets
                 if not (cell["spelled"] and cell["spelled_required"] and cell["spelled_session_values"])]
    if unspelled:
        problems.append("the row %s declares the operator face %s as one name with two paths and does not"
                        " spell out the per-parameter cells of %r (a row that carries two paths says which"
                        " path honors which parameter, cell by cell)"
                        % (row["name"], row["face"], unspelled))
    here = [cell["name"] for cell in facets
            if ON_THE_SESSION_WAY in cell["paths"] or AS_A_PIN_ON_THE_SESSION_WAY in cell["paths"]]
    headless_only = [cell["name"] for cell in facets
                     if ON_THE_HEADLESS_WAY in cell["paths"]
                     and ON_THE_SESSION_WAY not in cell["paths"]
                     and AS_A_PIN_ON_THE_SESSION_WAY not in cell["paths"]]
    if not here:
        problems.append("the row %s declares the operator face %s and not one parameter this path takes:"
                        " what is left is a name, not the two parameter tables that name promises"
                        % (row["name"], row["face"]))
    if not headless_only:
        problems.append("the row %s declares the operator face %s and not one parameter of the headless"
                        " entry alone: this is not the 'one name, two paths' it declares itself to be"
                        % (row["name"], row["face"]))
    differing = [cell for cell in facets
                 if cell["session_values"] and cell["session_values"] != cell["values"]]
    if not differing:
        problems.append("the row %s declares the operator face %s with two paths and not one parameter"
                        " where the two paths take different values: \"which path takes which value\""
                        " is then not a reading anywhere" % (row["name"], row["face"]))
    reported = [param for param in entry.get("params") or []]
    names_here = [str(param.get("name", "")) for param in reported]
    if names_here != [cell["name"] for cell in facets]:
        problems.append("the row %s carries the parameters %r and the registry reports %r for that name:"
                        " one name carries one table, so the two spellings have to be the same list"
                        % (row["name"], [cell["name"] for cell in facets], names_here))
        return problems
    for cell, param in zip(facets, reported):
        if bool(param.get("required")) != bool(cell["required"]):
            problems.append("the parameter %s of %s is declared required=%r and the registry reports"
                            " required=%r (that cell has one source: the declaration)"
                            % (cell["name"], row["name"], cell["required"], param.get("required")))
        if cell["values"] and [str(value) for value in param.get("values") or []] != \
                [value for value in cell["values"].split(",") if value]:
            problems.append("the parameter %s of %s declares the values %r and the registry reports %r"
                            % (cell["name"], row["name"],
                               [value for value in cell["values"].split(",") if value],
                               param.get("values")))
    return problems


def face_requirements_problems(row, entry):
    """这一行报出来的上下文那几位 == 表里那一列说的那几位。"""
    want = sorted(BITS_OF_CONTEXT[row["context"]])
    got = sorted(entry.get("context_requirements") or [])
    if want != got:
        return ("the operator %s reports the context requirements %r; its row declares %s (which means %r)"
                % (row["face"], got, row["context"], want))
    if bool(entry.get("requires_context")) != bool(want):
        return "the operator %s reports requires_context=%r and its row declares %s" % (
            row["face"], entry.get("requires_context"), row["context"])
    return ""


def requirement_problems(rows, payload):
    """逐算子那一格：表里那一列 -> 报出来的那几位（两向、逐行点名）。"""
    declared = dict((entry["name"], entry) for entry in payload.get("operators") or [])
    problems = []
    for row in rows:
        if not row["face"]:
            continue
        if row["face"] not in declared:
            problems.append("the operator %s is not in the exit at all" % row["face"])
            continue
        problem = face_requirements_problems(row, declared[row["face"]])
        if problem:
            problems.append(problem)
    return problems


def second_list_problems(root):
    """旧那份第二名单不许回来：它的名字一个源文件里都不许再有；"两个造会话的名字写在同一行"
    这种写法（那份名单的形状）也不许再有。-> [(相对路径, 行号, 那一行)]"""
    problems = []
    for path in source_files(root):
        for number, line in enumerate(read(path).split("\n"), 1):
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            if SECOND_LIST_MARK in line:
                problems.append((rel, number, line.strip()[:120]))
                continue
            quoted = [name for name in CREATING_NAMES if '"%s"' % name in line]
            if len(quoted) > 1:
                problems.append((rel, number, line.strip()[:120]))
    return problems


class TheScriptDrivesTheSessionThroughTheOperatorTest(unittest.TestCase):
    """脚本入口：一条会话动作经**算子**跑起来，答案里那份数据可以直接下标。"""

    @classmethod
    def setUpClass(cls):
        environment = gui_environment()
        os.makedirs(TMP, exist_ok=True)
        cls.script = os.path.join(TMP, "drive.py")
        with open(cls.script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(DRIVE)
        env = dict(os.environ)
        env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["MMDM_DATA_DIR"] = os.path.join(TMP, "script-entry-data")
        for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
            env.pop(name, None)
        cls.proc = subprocess.run([environment.exe, SCRIPT_ENTRY, "--script", cls.script,
                                   "--model", MODEL, "--motion", MOTION],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT, env=env)
        cls.fields = fields_of(cls.proc.stdout)

    def test_the_run_itself_is_green(self):
        self.assertEqual(self.proc.returncode, 0, fold(self.proc.stdout + self.proc.stderr))
        self.assertIn("RAN", self.fields, "the script printed nothing the criterion can read: %s"
                      % fold(self.proc.stdout + self.proc.stderr))

    def unique(self, key):
        #   脚本入口把印出来的东西报两遍（解释器自己的 stdout 一份、那一条入口的结论一份）：
        #   这份读数是**读了什么**，所以取集合，不看读到几次。
        return sorted(set(self.fields.get(key) or []))

    def test_the_answer_carries_the_session_state_and_it_can_be_indexed(self):
        self.assertEqual(self.unique("RAN"), ["True"],
                         "the operator entry did not run in a front end that has a session: %s"
                         % fold(self.proc.stdout + self.proc.stderr))
        #   下标访问就是判据：那一格是**解析好的对象**，不是一段文本。
        self.assertEqual(self.unique("DATA_FRAME"), ["5"],
                         "the data half of the answer does not say which frame it scrubbed to: %s"
                         % fold(self.proc.stdout + self.proc.stderr))
        self.assertEqual(self.unique("DATA_SURFACE"), ["script_entry"],
                         "the data half does not say which front end it came out of: %s"
                         % fold(self.proc.stdout + self.proc.stderr))
        self.assertTrue(self.unique("TEXT"), "the answer carries no text conclusion at all")

    def test_the_old_face_reads_the_same_frame(self):
        self.assertEqual(self.unique("OLD_FACE_FRAME"), ["5"],
                         "the old face and the operator face disagree about the session they just drove: %s"
                         % fold(self.proc.stdout + self.proc.stderr))

    def test_the_actions_that_name_a_window_are_refused_and_do_nothing(self):
        #   离屏那个空壳不算窗口：这两条按具名拒绝（rc=2）结束 —— 而同一个前端里 set_frame 跑过了
        #   （上面那条），所以这不是"什么都跑不了"。
        self.assertEqual(self.unique("REFUSED"), ["screenshot 2", "window 2"],
                         "the two window actions were not refused by name (rc=2): %s"
                         % fold(self.proc.stdout + self.proc.stderr))
        self.assertNotIn("NOT_REFUSED", self.fields)
        self.assertNotIn("OTHER", self.fields)
        #   什么都没做：会话账那一格计数与那份状态一个字节都不动。
        self.assertEqual(self.unique("ACCOUNT_BEFORE"), self.unique("ACCOUNT_AFTER"),
                         "a refused action touched the session account: %s"
                         % fold(self.proc.stdout + self.proc.stderr))
        self.assertEqual(self.unique("FRAME_AFTER"), ["5"],
                         "a refused action moved the session: %s"
                         % fold(self.proc.stdout + self.proc.stderr))


class TheControlPortAnswersWithBothHalvesTest(unittest.TestCase):
    """控制端口：一条 run_operator 请求拿到文本结论**与**那份数据；要窗口那两条什么都没做。"""

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="t124-port")
        cls.script_report = cls.ask({"op": "run_script", "script": "import mmdm\nmmdm.invoke_operator('open_model', path=%r)['data']\n"
                                                             "mmdm.invoke_operator('open_motion', path=%r)['data']\n"
                                                             % (MODEL, MOTION)})
        cls.answer = cls.ask({"op": "run_operator", "operator": "set_frame",
                              "params": {"frame": "7"}, "context": "invoke"})
        cls.refusals = dict((name, cls.ask({"op": "run_operator", "operator": name, "params": params,
                                            "context": "invoke"}))
                            for name, params in (("window", {}),
                                                 ("screenshot", {"path": "only-if-real-window.png"})))
        cls.execute_path = cls.ask({"op": "run_operator", "operator": "set_frame",
                                    "params": {"frame": "7"}, "context": "execute"})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request)

    def test_the_session_was_open_for_this_request(self):
        self.assertEqual(self.script_report.get("exit_code"), 0, fold(json.dumps(self.script_report))[:600])

    def test_the_answer_carries_the_conclusion_and_the_data(self):
        answer = self.answer
        self.assertEqual(answer.get("exit_code"), 0, fold(json.dumps(answer))[:900])
        self.assertTrue(answer.get("text", "").strip(), "the answer carries no text conclusion")
        self.assertIn("set_frame", answer.get("text", ""),
                      "the text conclusion does not name the action that ran: %r" % answer.get("text"))
        data = answer.get("data")
        self.assertIsInstance(data, dict,
                              "the answer carries no data cell (it has to be one JSON object): %r"
                              % (data,))
        self.assertEqual(data.get("frame"), 7, "the data cell does not report the frame just scrubbed to")
        self.assertEqual(data.get("surface"), "control_port",
                         "the data cell does not say which front end it came out of")
        self.assertEqual(answer.get("state"), data,
                         "the envelope's own state readings and the data cell disagree about the session")

    def test_the_two_window_actions_are_refused_by_name_and_do_nothing(self):
        before = self.answer.get("state") or {}
        self.assertTrue(before, "the control group has no state readings => this criterion spins on nothing")
        for name, answer in sorted(self.refusals.items()):
            with self.subTest(operator=name):
                self.assertEqual(answer.get("exit_code"), 2,
                                 "a refusal has to be exit code 2 (nothing was done): %s"
                                 % fold(json.dumps(answer))[:900])
                self.assertIs(answer.get("refused"), True, fold(json.dumps(answer))[:900])
                self.assertTrue(answer.get("refusal", "").startswith(name + ":"),
                                "the refusal has to name the action it refused: %r" % answer.get("refusal"))
                self.assertIn("window", answer.get("refusal", ""),
                              "the refusal has to name what is missing: %r" % answer.get("refusal"))
                self.assertNotIn("data", answer,
                                 "a refused answer carries the data half: %r" % sorted(answer))
                state = answer.get("state") or {}
                self.assertEqual(state.get("account_lines"), before.get("account_lines"),
                                 "the refusal touched the session account: %s"
                                 % fold(json.dumps(answer))[:600])
                self.assertEqual(state.get("frame"), 7, "the refusal moved the session")

    def test_the_execute_path_is_no_such_entry_not_a_judgement(self):
        answer = self.execute_path
        self.assertEqual(answer.get("exit_code"), 3,
                         "the execute path has to be 'this front end has no such entry' (3), not a"
                         " judgement: %s" % fold(json.dumps(answer))[:900])


# ============================ 两个前端的算子表：相差的**正好**是界面层自己那几条 ============================
#
#   算子面这一块**不分层**：出口里没有第二块算子表，"这一版程序有哪些算子"由**注册表里有没有这条**
#   说话，而注册表是链接期拼出来的（每一个前端各交一次界面层那份清单）。所以判据要做的就是把两个
#   前端的出口各读一次，判那条等号：**有界面层那一版 == 没有界面层那一版 + 界面层自己那几条**，
#   顺序与逐格都相同。
#
#   这一条同时是那条切割线的可判形式：没有窗口的那一版**没有这两个名字**（不是"有但拒绝"）。
#   两个名字的行为面（那边一个答"没有这条算子"、这边答"缺窗口"）由 tests/test_135 / test_137 判。


def gui_operators():
    """窗口那个前端的算子表（`mmdm_gui.exe --api-json`）：一次窗口冷启，读的是**它自己**的注册表。"""
    environment = gui_environment()
    variables = dict(os.environ)
    variables["PATH"] = environment.qt_bin + os.pathsep + variables.get("PATH", "")
    variables["QT_QPA_PLATFORM"] = "offscreen"
    variables["MMDM_DATA_DIR"] = os.path.join(TMP, "api-json-data")
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
        variables.pop(name, None)
    os.makedirs(TMP, exist_ok=True)
    proc = subprocess.run([environment.exe, "--api-json"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT, env=variables)
    if proc.returncode != 0:
        raise AssertionError("mmdm_gui --api-json answered rc=%s: %s"
                             % (proc.returncode, fold(proc.stderr)))
    payload = json.loads(proc.stdout)
    return list(payload.get("operators") or [])


def front_end_difference_problems(headless, windowed):
    """两个前端的算子表：windowed == headless + 界面层那几条（逐格、按名字序）。-> (问题, 多出来的名字)"""
    problems = []
    if not headless or not windowed:
        problems.append("one of the two exits reported no operator at all (%d / %d): this reading judges"
                        " nothing" % (len(headless), len(windowed)))
        return problems, []
    headless_names = [str(row.get("name")) for row in headless]
    windowed_names = [str(row.get("name")) for row in windowed]
    missing = [name for name in headless_names if name not in windowed_names]
    if missing:
        problems.append("the front end that has the interface layer does not report %r, and the one that"
                        " has not does: that is not a difference that layer can explain" % (missing,))
    extra = [name for name in windowed_names if name not in headless_names]
    if not extra:
        problems.append("the two front ends report the same operator names (%d of them): 'the interface"
                        " layer registers its own operators' is not readable here" % len(headless_names))
    #   逐格：两版都有的那些行必须**完全相同**（同一份声明搬了住址，对外说的每个字节都不动）。
    table = dict((str(row.get("name")), row) for row in headless)
    for row in windowed:
        name = str(row.get("name"))
        if name in table and table[name] != row:
            problems.append("the operator %s is reported differently by the two front ends: %r vs %r"
                            % (name, table[name], row))
    return problems, extra


class TheInterfaceLayerRegistersItsOwnOperatorsTest(unittest.TestCase):
    """机读出口那一族：两个前端的算子表相差的**正好**是界面层自己那几条。"""

    @classmethod
    def setUpClass(cls):
        cls.headless = list(api_json_payload().get("operators") or [])
        cls.windowed = gui_operators()
        cls.problems, cls.extra = front_end_difference_problems(cls.headless, cls.windowed)
        print("[T124] %d operator(s) on the front end with no interface layer, %d on the window one,"
              " %r only there" % (len(cls.headless), len(cls.windowed), cls.extra))

    def test_the_two_front_ends_differ_by_exactly_the_interface_layers_own_operators(self):
        self.assertEqual(self.problems, [], "\n".join(self.problems))
        #   正控：这一条真的读到了两张表（否则上面那句"没问题"是空转的）。
        self.assertGreaterEqual(len(self.headless), 20,
                                "only %d operator(s) on the front end with no interface layer"
                                % len(self.headless))

    def test_the_names_that_layer_adds_are_not_on_the_front_end_that_has_no_layer(self):
        headless_names = [str(row.get("name")) for row in self.headless]
        for name in self.extra:
            with self.subTest(operator=name):
                self.assertNotIn(name, headless_names,
                                 "%s is on the front end that has no interface layer" % name)

    def test_a_name_the_other_front_end_dropped_turns_it_red_and_names_it(self):
        """反证：从窗口那一版里抽掉一条**两版都有**的算子 ⇒ 同一个判定必须红并点名。"""
        self.assertEqual(self.problems, [], "the control group is red to begin with")
        victim = str(self.headless[-1].get("name"))
        dropped = [row for row in self.windowed if str(row.get("name")) != victim]
        problems, _extra = front_end_difference_problems(self.headless, dropped)
        self.assertTrue(problems, "an operator the window front end quietly dropped stayed green")
        self.assertIn(victim, "\n".join(problems))

    def test_another_cell_on_a_shared_row_turns_it_red_and_names_it(self):
        """反证：把一条**两版都有**的算子的某一格改一个字 ⇒ 逐格那一条必须红并点名。"""
        victim = str(self.headless[0].get("name"))
        doctored = [dict(row, summary=str(row.get("summary")) + " (and another word)")
                    if str(row.get("name")) == victim else row for row in self.windowed]
        problems, _extra = front_end_difference_problems(self.headless, doctored)
        self.assertTrue(problems, "a shared operator reported differently by the two exits stayed green")
        self.assertIn(victim, "\n".join(problems))

    def test_two_tables_that_are_the_same_turns_it_red(self):
        """反证：喂两份**一样**的表（没有界面层那一份交空表的坏形状）⇒ 必须红并点名。"""
        problems, _extra = front_end_difference_problems(self.headless, self.headless)
        self.assertTrue(problems, "two identical operator tables stayed green: then 'the layer adds its"
                                  " own operators' is not readable")


if __name__ == "__main__":
    unittest.main(verbosity=2)
