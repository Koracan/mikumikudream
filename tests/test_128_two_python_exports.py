#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""两个 Python 出口分家：算子层那一层与界面层那一层各有一个模块。

判的是行为与集合，不判措辞：

* **一个前端有哪两层是行为说了算**：命令行那个程序里 `import mmdm_gui` 在 **import 期**就失败，
  给的是**具名**的话（说清这个前端没有窗口那一层），而不是解释器那句 "No module named"（那句话
  分不出"名字打错"与"这一版没有这一层"）；失败之后 import 后面那一句没跑（当场失败 = 那一条路
  什么都没做）。
* **机读出口按层报那两块**：算子层那一块每个前端都有；界面层那一块**只有真的有那一层的那个前端**
  才报 —— 命令行那一份里它**整个缺席**（缺席就是"没有这一层"，不是一张空表）。
* **两块都真的装上了**：窗口那个程序里两个模块都 import 得进来，而出口报的入口 / 拒绝与那个模块
  **真的有**的东西**双向**对得上（出口说有的模块里就得有；模块里有的出口就得说）。
* **界面层那条能力真的能被脚本调用**：问一句 / 要一个路径，答复由**驱动方**喂（与窗口自己点对话框
  那条路**同一个**答案队列），没答复了、答复不在那一列里、类别名不认识，三样都点名拒绝
  （拒绝 = 什么都没做，不是"挑一个能跑下去的解释"）。
* **拒绝只有一族**：两个模块给的是**同一个类对象**，脚本 except 一个名字就接得住两个出口。
* **文档里那四段示例真的跑**：每条 entry 的用法介绍那一段示例从**渲染出来的那份文档**里读出来、
  **原样**插进探针跑一遍 —— 于是"入口表说有几条 entry"与"文档说它们怎么用、那几行真跑得起来"由
  同一次启动读出来（execute_operator 那一段在命令行那个程序里再跑一次，两台程序必须印同一行）。

反证：把第二块摘掉 / 往命令行那一份里塞一个**空**的第二块 / 把入口名改一个字符 / 把那一句拒绝
换成解释器那句 "No module named" ⇒ 同一个判定必须红并点名它（TheCounterProofTest）。
"""
# WINDOW-MODULE: 本模块起窗口进程（**五次**），所以它在 tests/run_all_collect.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算（那一笔里逐条写了这五次各买什么）：机读出口那次
#   （mmdm_gui --api-json —— 它不建窗口也不起解释器，但它是一次 mmdm_gui.exe 的进程启动）、脚本入口那次
#   （mmdm_gui python --script：那一次把两个模块都 import 进来，把文档自己那四段示例跑一遍，
#   并真的问一句 / 要一个路径 —— 示例与那几条拒绝臂共用同一条答案队列）、
#   "纯读"那三次（空目录里的出口 / 认不出来的平台名下的出口 + 那条控制组的真窗口入口）。
#   命令行那一侧的三条（它自己的 --api-json、文档里那段 execute_operator 示例、import 那条脚本）
#   都是普通进程。
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_59_window_wiring import gui_environment   # noqa: E402 —— Qt 的 bin 目录只有这一份读法
from test_59_window_wiring import run_raw as run_gui  # noqa: E402 —— 窗口那条路的启动器只有这一份

import api_doc                                         # noqa: E402 —— 那份文档的渲染/解析（同一份实现）
import tmp_root                                        # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
TMP = tmp_root.tmp_dir("t128-two-python-exports")

#: 出口里那两块的键（形状钉在 src/cli/api_json.h）：算子层那一块、界面层那一块。
OPERATOR_BLOCK_KEY = "python_module"
UI_BLOCK_KEY = "python_module_gui"
#: 那一块的每一块里那三格。
BLOCK_KEYS = ("name", "entries", "refusals")
#: 那句"这个前端没有窗口那一层"的**具名事实**：判据按它读"说清了缺的是哪一层"，不抄整句话。
LAYER_MARK = "window layer"
#: 解释器自己那句"没有这个名字"：它必须**不是**这一条出口给的话。
NOT_FOUND_MARK = "No module named"
#: 脚本入口那一段探针（真跑一次，读回来的都是它自己印的；两个模块的那些名字从**模块本身**读，
#: 不在这份判据里另抄一张名单）。它分两半：**头**（那几条读数）与**尾**（那三条拒绝臂），中间夹着
#: **文档自己那四条 entry 的示例**（原样插进去，见 probe_source）—— 于是"这两个模块真的有哪几条
#: entry"与"文档说那几条 entry 怎么用、那几行真跑得起来"由**同一次**启动读出来。
PROBE_HEAD = r'''
import types

import mmdm
import mmdm_gui


def surface(module):
    names = [name for name in dir(module) if not name.startswith("_")]
    functions = sorted(name for name in names
                       if isinstance(getattr(module, name), types.BuiltinFunctionType))
    classes = sorted(name for name in names if isinstance(getattr(module, name), type))
    return functions, classes


print("OPERATOR_NAME", mmdm.__name__)
print("UI_NAME", mmdm_gui.__name__)
for label, module in (("OPERATOR", mmdm), ("UI", mmdm_gui)):
    functions, classes = surface(module)
    print(label + "_FUNCTIONS", functions)
    print(label + "_CLASSES", classes)
print("SAME_REFUSAL_CLASS", int(mmdm_gui.ContextRefusedError is mmdm.ContextRefusedError))
'''

#: 探针的尾：文档那四段示例跑完之后的读数与三条拒绝臂（原文与从前逐字相同）。
PROBE_TAIL = r'''
print("FRAME_AFTER_THE_EXAMPLES", mmdm.invoke_operator("state")["data"]["frame"])
print("CHOICE", mmdm_gui.ask_choice("Save before quitting?", ["save", "discard", "cancel"]))
print("PATH", mmdm_gui.ask_path("save-project"))
for label, call in (
        ("BAD_ANSWER", lambda: mmdm_gui.ask_choice("Save before quitting?",
                                                   ["save", "discard", "cancel"])),
        ("NO_ANSWER_LEFT", lambda: mmdm_gui.ask_choice("Save before quitting?",
                                                       ["save", "discard", "cancel"])),
        ("UNKNOWN_KIND", lambda: mmdm_gui.ask_path("no-such-dialog-kind"))):
    try:
        print(label + "_WENT_THROUGH", call())
    except mmdm.ContextRefusedError as exc:
        print(label + "_REFUSED", exc.exit_code)
        print(label + "_SAID", str(exc))
    except BaseException as exc:
        print(label + "_OTHER", type(exc).__name__)
print("END")
'''

#: 文档那四段示例在探针里被这两行夹住（这两行只印 entry 的名字，所以"哪一段印的"读得回来）。
EXAMPLE_BEGIN = "DOC_EXAMPLE_BEGIN"
EXAMPLE_END = "DOC_EXAMPLE_END"
#: 产品自己那几行报告（解释器起来了 / 谁在问 / 答复从哪来）都以它开头：它们走的是同一个 stdout。
PRODUCT_LINE_PREFIX = "["
#: 那四段示例跑完之后的那一行：这一跑**自己**再读一次会话的帧号（与示例印的那一格是两处读数）。
FRAME_AFTER = "FRAME_AFTER_THE_EXAMPLES"

#: 命令行那一侧那个探针：import 之前印一句、之后印一句 —— "当场失败"于是是**可判**的（后一句没跑）。
IMPORT_PROBE = ("print('BEFORE')\n"
                "import mmdm_gui\n"
                "print('AFTER')\n")

#: 喂给那几条问题的答复（按顺序）：**文档里那两段示例**先各取一个（问一句取 save、要一个路径取这个
#: 路径），然后三条拒绝臂各取一个 —— 第三条 'nonsense' 不在那一列答案里，第四条那一次队列已经空了。
ASKED_PATH = os.path.join(TMP, "asked-save.project.json")
#: 文档里 invoke_operator 那一段示例要一台**有动作的**会话（它设一个帧号再读回来），所以这一次启动
#: 拿仓里那份小的、逐字节可复现的夹具开一台会话（物理关掉：那一段示例与物理无关）。
FIXTURE_MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
FIXTURE_MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
#: 一个**认不出来**的平台名：拿它起窗口那条路会死在 Qt 的初始化上，所以"这一跑没建窗口"这件事
#: 由"它照样是绿的"读出来；同一个名字下真的建窗口的那条路就是这条读数的控制组。
BLIND_PLATFORM = "no-such-platform-at-all"


#: 判据自己设的那几个注入，起窗口之前一律清掉（与 test_59 的 INJECTIONS 同一件事）。
INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS")


def rendered_api_doc(payload):
    """包内那份 Python API 文档的文本：**同一个**出口 + **同一份**渲染器（打包那一趟用的）。

    四条 entry 的用法介绍（连同各自的示例）就住在它里面，而这一族判据要跑的正是它里面那四段示例 ——
    这里只渲染，不改一个字。
    """
    return api_doc.api_doc_text(payload)


def documented_examples(text):
    """文档里每条 entry 的用法介绍那一段示例 -> [(entry 名, [那几行])]，顺序照文档。

    这是"文档自己那几行"的**唯一**取法：判据把它们原样插进探针，不另抄一份脚本、也不改一个字。
    """
    found = []
    for name, section in api_doc.api_doc_entry_sections(text).items():
        if section.get("example"):
            found.append((name, list(section["example"])))
    return found


def probe_source(examples):
    """那一段探针的整段源码：头 + **文档自己那几段示例**（原样）+ 尾。"""
    parts = [PROBE_HEAD.strip(chr(10)), ""]
    parts.append("print(%r)" % "DOC_EXAMPLES_BEGIN")
    for name, lines in examples:
        parts.append("print(%r)" % (EXAMPLE_BEGIN + " " + name))
        parts.extend(lines)
        parts.append("print(%r)" % (EXAMPLE_END + " " + name))
    parts.append("print(%r)" % "DOC_EXAMPLES_END")
    parts.append(PROBE_TAIL.strip(chr(10)))
    return chr(10).join(parts) + chr(10)


def example_output(stdout, name):
    """探针印出来的那一段示例的输出（两行标记之间那几行）-> [行]；那一段没跑到头 -> None。

    **产品自己那几行**（谁在问、答复从哪来、解释器起来了：它们都以一个方括号开头）落的是同一个
    stdout，所以这里按那个形状把它们滤掉 —— 这一段读的是**脚本自己印的那几行**。
    """
    begin, end = EXAMPLE_BEGIN + " " + name, EXAMPLE_END + " " + name
    lines = str(stdout or "").splitlines()
    if begin not in lines:
        return None
    start = lines.index(begin)
    if end not in lines[start + 1:]:
        return None
    return [line for line in lines[start + 1:lines.index(end, start)]
            if not line.strip().startswith(PRODUCT_LINE_PREFIX)]


def cli_example_source(examples):
    """命令行那一跑要读的那一段：**文档里 execute_operator 那一段示例**（原样，夹在标记里）。

    夹标记是必需的：命令行那个程序也会印自己那几行报告，而这一跑要比的是**示例自己印的那一行**。
    没有那一段 -> None（那一次就不跑，也不许拿一个空脚本来冒充它）。
    """
    for name, lines in examples:
        if name == "execute_operator":
            return (chr(10).join(["print(%r)" % (EXAMPLE_BEGIN + " " + name)] + list(lines)
                                 + ["print(%r)" % (EXAMPLE_END + " " + name)]) + chr(10))
    return None


def run_window_in(directory, *argv, env=None, timeout=300):
    """在本模块自己的那个空目录里起一次窗口二进制（**只**为"它写不写文件"这条读数用）。

    test_59 的启动器把 cwd 钉在仓库根上（它是那一族的读数需要的），而"什么都没写"要在**一个空目录**
    里看才判得准，所以这一条自己起一次：Qt 的 bin 目录仍然只有那一份读法（gui_environment），
    注入也照那一族清一遍。
    """
    environment = gui_environment()
    child = dict(os.environ)
    child["PATH"] = environment.qt_bin + os.pathsep + child.get("PATH", "")
    child["QT_QPA_PLATFORM"] = "offscreen"
    for name in INJECTIONS:
        child.pop(name, None)
    for name, value in (env or {}).items():
        child[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=child,
                          cwd=directory)


def run_mmdm(*argv, timeout=600):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def write_probe(name, source):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def fields_of(stdout):
    """脚本印出来的 KEY 值 行 -> {KEY: [值...]}（值保持字符串；同一段文本会被印两遍，取第一条）。"""
    found = {}
    for line in (stdout or "").splitlines():
        key, sep, value = line.partition(" ")
        if sep and key.isupper():
            found.setdefault(key, []).append(value.strip())
    return found


def first(fields, key):
    values = fields.get(key)
    return values[0] if values else None


# ---- 出口那一侧：按层报的那两块 ----

def module_blocks(payload):
    """出口按层报的那几块 -> {键: 块}：**只收真的报了的那一块**（没报 = 这个前端没有这一层）。"""
    found = {}
    for key in (OPERATOR_BLOCK_KEY, UI_BLOCK_KEY):
        block = payload.get(key)
        if isinstance(block, dict):
            found[key] = block
    return found


def block_shape_problems(label, block):
    """一块的形状：名字 / 入口 / 拒绝三格；入口与拒绝那两行各自的名字不重、非空、且**非空表**。"""
    problems = []
    if not isinstance(block, dict):
        return ["%s: the block is not an object: %r" % (label, block)]
    if set(block) != set(BLOCK_KEYS):
        problems.append("%s: the block carries the keys %r, every block carries %r"
                        % (label, sorted(block), list(BLOCK_KEYS)))
    if not (isinstance(block.get("name"), str) and block["name"].strip()):
        problems.append("%s: the block carries no module name: %r" % (label, block.get("name")))
    for key in ("entries", "refusals"):
        rows = block.get(key)
        if not isinstance(rows, list) or not rows:
            problems.append("%s: %s is not a non-empty list of rows: %r" % (label, key, rows))
            continue
        names = []
        for row in rows:
            if not isinstance(row, dict):
                problems.append("%s: a %s row is not an object: %r" % (label, key, row))
                continue
            names.append(str(row.get("name") if key == "entries" else row.get("exception")))
        if len(names) != len(set(names)):
            problems.append("%s: %s lists a name twice: %r" % (label, key, names))
        if any(not name.strip() for name in names):
            problems.append("%s: a %s row carries no name: %r" % (label, key, rows))
    return problems


def layer_problems(cli_payload, gui_payload, ui_name):
    """哪一个前端有哪一层，读的就是这两份出口。-> [点名的行]（空 = 完全一致）。

    "有"与"没有"按**那个键在不在**判：一个空块、一张空表、一个 null 都不是"没有这一层"，
    它们说的是"有这一层，里面什么都没有"—— 那是另一件事，所以它们一律红。
    """
    problems = []
    for label, payload in (("the command line's exit", cli_payload),
                           ("the window program's exit", gui_payload)):
        if OPERATOR_BLOCK_KEY not in payload:
            problems.append("%s: it reports no %s block at all (every front end has the operator"
                            " layer's exit)" % (label, OPERATOR_BLOCK_KEY))
    if UI_BLOCK_KEY not in gui_payload:
        problems.append("the window program's exit reports no %s block, so 'this front end has both"
                        " layers' cannot be read from it" % UI_BLOCK_KEY)
    else:
        problems += block_shape_problems("the window program's %s" % UI_BLOCK_KEY,
                                         gui_payload[UI_BLOCK_KEY])
        block = gui_payload[UI_BLOCK_KEY]
        reported = str(block.get("name") or "") if isinstance(block, dict) else ""
        if reported != ui_name:
            problems.append("the window program's %s block names %r, and the module that program"
                            " really has is named %r" % (UI_BLOCK_KEY, reported, ui_name))
    if UI_BLOCK_KEY in cli_payload:
        #   缺席就是"没有这一层"：一个空块（哪怕它是一张空表 / 一个空对象 / 一个 null）是另一件事 ——
        #   它会把"这个前端没有这一层"报成"有这一层，里面什么都没有"。
        problems.append("the command line's exit reports a %s block (%r): that block has to be"
                        " MISSING there - a front end with no window layer has no such module, and an"
                        " empty block would say 'it is there, with nothing in it'"
                        % (UI_BLOCK_KEY, cli_payload[UI_BLOCK_KEY]))
    return problems


def exit_module_names(payload):
    """出口按层报过的模块名（两块的 name 各一个）："这个前端报了哪几层"只有这一个读法。"""
    return sorted(str(block.get("name") or "") for block in module_blocks(payload).values())


def block_vs_module_problems(label, block, functions, classes):
    """出口那一块报的入口 / 拒绝 == 那个模块里**真的有**的东西（双向）。"""
    problems = []
    wanted_functions = sorted(str(row.get("name", "")) for row in block.get("entries") or []
                              if isinstance(row, dict))
    wanted_classes = sorted(str(row.get("exception", "")) for row in block.get("refusals") or []
                            if isinstance(row, dict))
    for kind, wanted, got in (("entry", wanted_functions, functions),
                              ("refusal", wanted_classes, classes)):
        for name in sorted(set(wanted) - set(got)):
            problems.append("%s: the exit reports the %s %s and the module does not have it"
                            % (label, kind, name))
        for name in sorted(set(got) - set(wanted)):
            problems.append("%s: the module has the %s %s and the exit does not report it"
                            % (label, kind, name))
    return problems


def import_refusal_problems(returncode, stdout, stderr):
    """命令行那个程序里 import 界面层那个出口：当场失败 + 具名的话。-> [点名的行]"""
    problems = []
    if returncode == 0:
        problems.append("importing mmdm_gui on the command line front end went through (rc=0):"
                        " nothing was refused at all")
    if "BEFORE" not in (stdout or ""):
        problems.append("the script's first line did not run, so 'the import failed' cannot be told"
                        " apart from 'nothing ran'")
    if "AFTER" in (stdout or ""):
        problems.append("the line after the import ran: the failure is not at import time")
    message = stderr or ""
    if NOT_FOUND_MARK in message:
        problems.append("the failure says %r, which is the interpreter's own 'no such name'"
                        " sentence: it cannot tell a misspelled name from 'this version has no such"
                        " layer'" % NOT_FOUND_MARK)
    if "mmdm_gui" not in message:
        problems.append("the failure does not name the module that is not here: %s" % fold(message))
    if LAYER_MARK not in message:
        problems.append("the failure does not say which layer this front end has not got (the named"
                        " fact %r): %s" % (LAYER_MARK, fold(message)))
    return problems


class TheTwoExportsReadings(object):
    """这一趟的那几份读数（各起一次进程）：两份出口、一次脚本入口、一次命令行上的失败。"""

    cache = None

    @classmethod
    def readings(cls):
        if cls.cache is not None:
            return cls.cache
        os.makedirs(TMP, exist_ok=True)
        cli_exit = run_mmdm("--api-json")
        gui_exit = run_gui("--api-json")
        #   文档（那四条 entry 的示例住在它里面）由**同一个**出口渲染，然后把那几段示例**原样**插进
        #   探针：这一次启动既读模块表面，也把文档自己那几行跑一遍。
        doc = rendered_api_doc(json.loads(gui_exit.stdout))
        examples = documented_examples(doc)
        probe = write_probe("ask_probe.py", probe_source(examples))
        import_probe = write_probe("import_probe.py", IMPORT_PROBE)
        #   execute_operator 那一段在**命令行那个程序**里也跑一次（它就是"命令行走的那条路"）：
        #   两台程序印出来的那一行必须是同一行。
        cli_example = write_probe("execute_example.py", cli_example_source(examples))
        asked = run_gui("python", "--script", probe, "--model", FIXTURE_MODEL,
                        "--motion", FIXTURE_MOTION, "--profile", "none",
                        env={"MMDM_FILE_DIALOG_ANSWERS":
                             "save;" + ASKED_PATH + ";save;" + ASKED_PATH + ";nonsense"})
        cli_ran = run_mmdm("-b", "--python", cli_example)
        refused = run_mmdm("-b", "--python", import_probe)
        #   纯读那三条（各一次进程）：一个**空目录**里的、一个平台名认不出来时的、
        #   以及那个平台名认不出来时**真的建窗口**那一条路（控制组：它必须起不来）。
        empty = os.path.join(TMP, "empty-cwd")
        shutil.rmtree(empty, ignore_errors=True)
        os.makedirs(empty, exist_ok=True)
        empty_exit = run_window_in(empty, "--api-json")
        blind_exit = run_window_in(empty, "--api-json", env={"QT_QPA_PLATFORM": BLIND_PLATFORM})
        blind_window = run_window_in(empty, "self_test", env={"QT_QPA_PLATFORM": BLIND_PLATFORM})
        cls.cache = {
            "cli_exit": cli_exit,
            "gui_exit": gui_exit,
            "asked": asked,
            "refused": refused,
            "doc": doc,
            "examples": examples,
            "cli_ran": cli_ran,
            "empty_cwd": empty,
            "empty_exit": empty_exit,
            "blind_exit": blind_exit,
            "blind_window": blind_window,
            "cli_payload": json.loads(cli_exit.stdout),
            "gui_payload": json.loads(gui_exit.stdout),
            "fields": fields_of(asked.stdout),
        }
        return cls.cache


class TheFrontEndKnowsItsOwnLayersTest(unittest.TestCase):
    """命令行那一份只有算子层那一块；窗口那一份两块都在（判的是那两块的集合）。"""

    @classmethod
    def setUpClass(cls):
        cls.data = TheTwoExportsReadings.readings()
        cls.cli_payload = cls.data["cli_payload"]
        cls.gui_payload = cls.data["gui_payload"]
        cls.ui_name = first(cls.data["fields"], "UI_NAME") or ""

    def test_the_ui_block_names_the_module_the_window_program_really_has(self):
        self.assertTrue(self.ui_name, "the probe printed no module name: %s"
                        % fold(text_of(self.data["asked"])))
        problems = layer_problems(self.cli_payload, self.gui_payload, self.ui_name)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_command_line_exit_reports_only_the_operator_layer(self):
        """命令行那一份里按层报过的模块名**只有**算子层那一个（两块的这一侧只有一块）。"""
        self.assertEqual(exit_module_names(self.cli_payload),
                         [str(self.cli_payload[OPERATOR_BLOCK_KEY]["name"])],
                         "the command line's exit reported something other than the one module that"
                         " front end has: %r" % (exit_module_names(self.cli_payload),))
        self.assertNotIn(UI_BLOCK_KEY, self.cli_payload)

    def test_the_window_program_reports_two_blocks_and_they_are_two_modules(self):
        blocks = module_blocks(self.gui_payload)
        self.assertEqual(sorted(blocks), [OPERATOR_BLOCK_KEY, UI_BLOCK_KEY],
                         "the window program's exit is not those two blocks: %r" % (sorted(blocks),))
        names = exit_module_names(self.gui_payload)
        self.assertEqual(sorted(names),
                         sorted([self.ui_name, str(self.gui_payload[OPERATOR_BLOCK_KEY]["name"])]),
                         "the two blocks do not name the two modules that program has: %r" % (names,))

    def test_the_exit_is_read_only_on_this_side_too(self):
        for label, proc in (("the command line's", self.data["cli_exit"]),
                            ("the window program's", self.data["gui_exit"])):
            with self.subTest(exit=label):
                self.assertEqual(proc.returncode, 0, text_of(proc))
                for line in (proc.stdout or "").splitlines():
                    self.assertFalse(line.startswith(("[OK]", "[INFO]", "[FAIL]")),
                                     "%s exit printed operator run output: %r" % (label, line))


class TheExitIsPureReadTest(unittest.TestCase):
    """机器可读的那一份是**纯读**：不写任何文件、不起解释器、不跑算子、也不建窗口。"""

    @classmethod
    def setUpClass(cls):
        cls.data = TheTwoExportsReadings.readings()

    def test_it_reads_only_and_leaves_nothing_in_an_empty_directory(self):
        proc = self.data["empty_exit"]
        self.assertEqual(proc.returncode, 0, text_of(proc))
        json.loads(proc.stdout)   # 真的把那一份对象写完了（不是半个 JSON）
        self.assertEqual(os.listdir(self.data["empty_cwd"]), [],
                         "this exit created files in an empty directory: %s" % self.data["empty_cwd"])
        self.assertNotIn("embedded CPython", text_of(proc),
                         "the exit started the embedded interpreter (that line is printed exactly"
                         " when it starts): %s" % fold(text_of(proc)))

    def test_it_prints_no_operator_output(self):
        for label, proc in (("the command line's", self.data["cli_exit"]),
                            ("the window program's", self.data["gui_exit"]),
                            ("the window program's in an empty directory", self.data["empty_exit"])):
            with self.subTest(exit=label):
                self.assertEqual(proc.returncode, 0, text_of(proc))
                for line in (proc.stdout or "").splitlines():
                    self.assertFalse(line.startswith(("[OK]", "[INFO]", "[FAIL]")),
                                     "%s exit printed operator run output: %r" % (label, line))

    def test_it_never_builds_a_window_and_the_control_group_says_that_reading_has_teeth(self):
        """平台名认不出来时：出口照旧绿且逐字节相同；真建窗口那条路起不来（控制组）。"""
        control = self.data["blind_window"]
        self.assertNotEqual(control.returncode, 0,
                            "the control group (an entry that really builds a window) came up under a"
                            " platform name Qt cannot initialise (%r) => this reading cannot tell"
                            " 'no window' from 'a window that happened to work': %s"
                            % (BLIND_PLATFORM, fold(text_of(control))))
        blind = self.data["blind_exit"]
        self.assertEqual(blind.returncode, 0, text_of(blind))
        self.assertEqual(blind.stdout, self.data["gui_exit"].stdout,
                         "the exit answered differently under %r, so it touched the window layer:"
                         " %s" % (BLIND_PLATFORM, fold(text_of(blind))))
        self.assertEqual(self.data["empty_exit"].stdout, self.data["gui_exit"].stdout,
                         "the exit answered differently from another working directory: %s"
                         % fold(text_of(self.data["empty_exit"])))


class TheTwoBlocksAreTheModulesThatAreReallyThereTest(unittest.TestCase):
    """出口报的入口 / 拒绝 == 窗口那个程序里那两个模块**真的有**的东西（双向）。"""

    @classmethod
    def setUpClass(cls):
        cls.data = TheTwoExportsReadings.readings()
        cls.fields = cls.data["fields"]

    def module_names(self, key):
        value = first(self.fields, key)
        self.assertIsNotNone(value, "the probe printed no %s line: %s" % (key, fold(text_of(self.data["asked"]))))
        return sorted(ast.literal_eval(value))

    def test_the_operator_layer_block_is_the_module_that_is_there(self):
        problems = block_vs_module_problems("mmdm", self.data["gui_payload"][OPERATOR_BLOCK_KEY],
                                            self.module_names("OPERATOR_FUNCTIONS"),
                                            self.module_names("OPERATOR_CLASSES"))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_ui_layer_block_is_the_module_that_is_there(self):
        problems = block_vs_module_problems("mmdm_gui", self.data["gui_payload"][UI_BLOCK_KEY],
                                            self.module_names("UI_FUNCTIONS"),
                                            self.module_names("UI_CLASSES"))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_refusal_the_ui_block_names_is_the_operator_layer_class_itself(self):
        """两个出口给的拒绝是**同一个类对象**：脚本 except 一个名字就接得住两个出口。"""
        self.assertEqual(first(self.fields, "SAME_REFUSAL_CLASS"), "1",
                         "mmdm_gui's refusal class is not mmdm's own class object: %s"
                         % fold(text_of(self.data["asked"])))
        ui_refusals = [row["exception"] for row in self.data["gui_payload"][UI_BLOCK_KEY]["refusals"]]
        operator_refusals = [row["exception"] for row in
                             self.data["gui_payload"][OPERATOR_BLOCK_KEY]["refusals"]
                             if row["status"] == "ContextRefused"]
        self.assertEqual(ui_refusals, operator_refusals,
                         "the ui layer declares a refusal that the operator layer does not declare")


class TheCommandLineFrontEndHasNoUiExitTest(unittest.TestCase):
    """没有窗口那个前端里，界面层那个出口**在 import 期就具名拒绝**。"""

    @classmethod
    def setUpClass(cls):
        cls.data = TheTwoExportsReadings.readings()

    def test_the_import_fails_by_name_and_nothing_after_it_runs(self):
        proc = self.data["refused"]
        problems = import_refusal_problems(proc.returncode, proc.stdout, proc.stderr)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertNotEqual(proc.returncode, 0, text_of(proc))

    def test_the_window_program_imports_both_modules(self):
        """控制组：同一条探针在窗口那个程序里跑到头（否则上面那条对任何东西都成立）。"""
        self.assertIn("END", self.data["asked"].stdout or "",
                      "the probe did not run to its end in the window program: %s"
                      % fold(text_of(self.data["asked"])))
        self.assertTrue(first(self.data["fields"], "UI_NAME"),
                        "the window program did not import the ui layer's module: %s"
                        % fold(text_of(self.data["asked"])))


class TheUiLayerCapabilityIsCallableFromAScriptTest(unittest.TestCase):
    """问一句 / 要一个路径：答复由驱动方喂，没有答复或答复不合规一律点名拒绝。"""

    @classmethod
    def setUpClass(cls):
        cls.data = TheTwoExportsReadings.readings()
        cls.fields = cls.data["fields"]

    def test_the_question_comes_back_with_the_answer_the_driver_fed(self):
        self.assertEqual(first(self.fields, "CHOICE"), "save",
                         "the question did not come back with the answer fed to the queue: %s"
                         % fold(text_of(self.data["asked"])))

    def test_the_path_is_the_one_the_driver_fed(self):
        self.assertEqual(first(self.fields, "PATH"), ASKED_PATH,
                         "the path the script was given is not the one the driver fed: %s"
                         % fold(text_of(self.data["asked"])))

    def test_an_answer_that_is_not_one_of_the_answers_is_refused_and_named(self):
        self.assertEqual(first(self.fields, "BAD_ANSWER_REFUSED"), "2",
                         "an answer outside the closed set was not refused (rc=2): %s"
                         % fold(text_of(self.data["asked"])))
        said = first(self.fields, "BAD_ANSWER_SAID") or ""
        self.assertIn("nonsense", said, "the refusal does not name the answer it judged: %s" % said)
        for option in ("save", "discard", "cancel"):
            self.assertIn(option, said,
                          "the refusal does not name the answers this question takes: %s" % said)
        self.assertIsNone(first(self.fields, "BAD_ANSWER_WENT_THROUGH"),
                          "the bad answer was accepted after all: %s" % fold(text_of(self.data["asked"])))

    def test_a_question_with_no_answer_left_is_refused(self):
        self.assertEqual(first(self.fields, "NO_ANSWER_LEFT_REFUSED"), "2",
                         "a question with nothing left in the queue was not refused: %s"
                         % fold(text_of(self.data["asked"])))
        self.assertIsNone(first(self.fields, "NO_ANSWER_LEFT_WENT_THROUGH"),
                          "a question with nothing left in the queue was answered: %s"
                          % fold(text_of(self.data["asked"])))

    def test_a_dialog_kind_that_is_not_declared_is_refused_and_named(self):
        self.assertEqual(first(self.fields, "UNKNOWN_KIND_REFUSED"), "2",
                         "an unknown kind of dialog was not refused: %s"
                         % fold(text_of(self.data["asked"])))
        said = first(self.fields, "UNKNOWN_KIND_SAID") or ""
        self.assertIn("no-such-dialog-kind", said,
                      "the refusal does not name the kind it judged: %s" % said)
        self.assertIn("save-project", said,
                      "the refusal does not name the kinds there are: %s" % said)

    def test_no_arm_took_the_other_refusal_route(self):
        """反证的前提：那三条取的是**拒绝**那一条路（不是"别的异常"），否则上面几条对任何东西成立。"""
        for label in ("BAD_ANSWER", "NO_ANSWER_LEFT", "UNKNOWN_KIND"):
            with self.subTest(arm=label):
                self.assertIsNone(first(self.fields, label + "_OTHER"),
                                  "%s raised something other than the refusal class: %s"
                                  % (label, fold(text_of(self.data["asked"]))))


class TheDocumentedExamplesRunOnTheWindowTest(unittest.TestCase):
    """文档里那四段示例（每条 entry 一段）**原样**喂进窗口那个程序的脚本入口，跑给文档自己看。

    为什么住在这里：这一族判的正是"那个程序里那两个模块真的有哪几条 entry"，而文档里那四段示例就是
    对着那四条 entry 写的调用 —— 于是"这几条 entry 在"与"文档说它们怎么用、那几行真的跑得起来"由
    **同一次**启动读出来，不为它另起一台窗口（示例与那几条拒绝臂共用同一条答案队列）。

    分辨力不靠常数：

      * invoke_operator 那一段印的帧号必须正是**它自己设的那个帧**（那个数从示例那几行里读出来，
        判据不手抄一个数），也正是这一跑随后**自己**读回来的那个帧；
      * ask_choice / ask_path 那两段印的是**驱动方喂进去的那两个答复**；
      * execute_operator 那一段在命令行那个程序里再跑一次，两台程序印出来的那一行必须相同。
    """

    @classmethod
    def setUpClass(cls):
        cls.data = TheTwoExportsReadings.readings()
        cls.examples = dict(cls.data["examples"])
        cls.stdout = cls.data["asked"].stdout or ""
        cls.fields = cls.data["fields"]

    def output_of(self, name):
        lines = example_output(self.stdout, name)
        self.assertIsNotNone(
            lines, "the %s example the document shows did not run to its end in the window program: %s"
            % (name, fold(text_of(self.data["asked"]))))
        return lines

    def test_the_document_shows_one_example_per_entry_and_they_all_ran(self):
        """控制组：文档读得出那几条 entry 各自的示例，而且四段都跑到了各自那两行标记之间。"""
        wanted = sorted(entry["name"] for key in (OPERATOR_BLOCK_KEY, UI_BLOCK_KEY)
                        for entry in self.data["gui_payload"][key]["entries"])
        self.assertTrue(wanted, "that export reports no module entry at all")
        self.assertEqual(sorted(self.examples), wanted,
                         "the document shows examples for %r and that export reports the entries %r"
                         % (sorted(self.examples), wanted))
        self.assertIn("DOC_EXAMPLES_END", self.stdout,
                      "the documented examples did not run to the end: %s"
                      % fold(text_of(self.data["asked"])))
        for name in wanted:
            with self.subTest(example=name):
                self.assertTrue(self.output_of(name),
                                "the %s example printed nothing at all: %s"
                                % (name, fold(text_of(self.data["asked"]))))

    def test_the_execute_example_prints_the_same_line_in_both_programs(self):
        """同一个出口两个程序：文档里那段 execute_operator 在命令行那个程序里印同一行。"""
        proc = self.data["cli_ran"]
        self.assertEqual(proc.returncode, 0,
                         "the documented execute_operator example did not run on the command line"
                         " front end (rc=%s): %s" % (proc.returncode, fold(text_of(proc))))
        printed = example_output(proc.stdout, "execute_operator")
        self.assertIsNotNone(printed, "the documented example printed nothing on the command line"
                             " front end: %s" % fold(text_of(proc)))
        self.assertEqual(printed, self.output_of("execute_operator"),
                         "the two programs printed different things for the same documented example:"
                         " %r vs %r" % (printed, self.output_of("execute_operator")))

    def test_the_invoke_example_prints_the_frame_it_set_and_the_session_agrees(self):
        source = chr(10).join(self.examples["invoke_operator"])
        asked = re.findall(r"frame=([0-9]+)", source)
        self.assertEqual(len(asked), 1,
                         "the documented example has to name exactly one frame it sets: %r" % source)
        self.assertEqual(self.output_of("invoke_operator"), [asked[0]],
                         "the documented example printed something else than the frame it set: %s"
                         % fold(text_of(self.data["asked"])))
        self.assertEqual(first(self.fields, FRAME_AFTER), asked[0],
                         "the session does not stand on the frame the documented example set: %s"
                         % fold(text_of(self.data["asked"])))

    def test_the_two_window_layer_examples_print_the_answers_the_driver_fed(self):
        self.assertEqual(self.output_of("ask_choice"), ["save"],
                         "the documented question did not come back with the answer the driver fed: %s"
                         % fold(text_of(self.data["asked"])))
        self.assertEqual(self.output_of("ask_path"), [ASKED_PATH],
                         "the documented path request did not come back with the path the driver fed: %s"
                         % fold(text_of(self.data["asked"])))


class TheCounterProofTest(unittest.TestCase):
    """反证：把这几条判据要看的每一格弄坏 ⇒ 同一个判定必须红并点名它。"""

    @classmethod
    def setUpClass(cls):
        cls.data = TheTwoExportsReadings.readings()
        cls.cli_payload = cls.data["cli_payload"]
        cls.gui_payload = cls.data["gui_payload"]
        cls.ui_name = first(cls.data["fields"], "UI_NAME") or ""

    def module_names(self, key):
        value = first(self.data["fields"], key)
        return sorted(ast.literal_eval(value)) if value else []

    def test_the_control_arm_is_silent(self):
        self.assertTrue(self.ui_name, "the counter-evidence has no module name to work with")
        self.assertEqual(layer_problems(self.cli_payload, self.gui_payload, self.ui_name), [])

    def test_taking_the_ui_block_out_of_the_window_exit_turns_it_red_and_names_it(self):
        payload = json.loads(json.dumps(self.gui_payload))
        del payload[UI_BLOCK_KEY]
        problems = layer_problems(self.cli_payload, payload, self.ui_name)
        self.assertTrue(problems, "a window exit with only one block is still green => this criterion"
                                  " spins on nothing")
        self.assertIn(UI_BLOCK_KEY, "\n".join(problems))

    def test_an_empty_block_in_the_command_line_exit_turns_it_red(self):
        """**空块**不是"缺席"：塞一张空表进去，这条判定必须红。"""
        payload = json.loads(json.dumps(self.cli_payload))
        payload[UI_BLOCK_KEY] = {"name": self.ui_name, "entries": [], "refusals": []}
        problems = layer_problems(payload, self.gui_payload, self.ui_name)
        self.assertTrue(problems, "an empty second block on the command line front end is still green"
                                  " => 'missing' and 'empty' cannot be told apart here")
        self.assertIn(UI_BLOCK_KEY, "\n".join(problems))

    def test_a_null_second_block_in_the_command_line_exit_turns_it_red(self):
        """**null** 也不是"缺席"：那个键在那儿就是"有这一层"，必须红。"""
        payload = json.loads(json.dumps(self.cli_payload))
        payload[UI_BLOCK_KEY] = None
        problems = layer_problems(payload, self.gui_payload, self.ui_name)
        self.assertTrue(problems, "a null second block on the command line front end is still green"
                                  " => 'missing' and 'null' cannot be told apart here")
        self.assertIn(UI_BLOCK_KEY, "\n".join(problems))

    def test_an_entry_nobody_implemented_turns_it_red_and_names_it(self):
        payload = json.loads(json.dumps(self.gui_payload))
        victim = payload[UI_BLOCK_KEY]["entries"][0]["name"]
        payload[UI_BLOCK_KEY]["entries"][0]["name"] = victim + "_not_in_the_module"
        problems = block_vs_module_problems(
            "mmdm_gui", payload[UI_BLOCK_KEY],
            [name for name in self.module_names("UI_FUNCTIONS") if name != victim],
            self.module_names("UI_CLASSES"))
        self.assertTrue(problems, "an entry nobody implemented is still green => this criterion spins"
                                  " on nothing")
        self.assertIn(victim + "_not_in_the_module", "\n".join(problems))

    def test_the_not_found_sentence_does_not_pass_for_the_named_refusal(self):
        """那句"没有这个名字"必须被判红：换掉消息文本，同一个判定就要红并点名它。"""
        real = self.data["refused"]
        self.assertEqual(import_refusal_problems(real.returncode, real.stdout, real.stderr), [],
                         "the control arm (the words the product really prints) is already red")
        problems = import_refusal_problems(1, "BEFORE\n",
                                           "ImportError: No module named 'mmdm_gui'\n")
        self.assertTrue(problems, "the interpreter's own 'no such name' sentence passes for the named"
                                  " refusal => the two cannot be told apart here")
        self.assertIn(NOT_FOUND_MARK, "\n".join(problems))

    def test_an_example_that_did_not_finish_reads_as_a_failed_one(self):
        """反证：标记那两行缺一半就不算"那一段跑过了"，也不许被读成一张空表。"""
        self.assertIsNone(example_output(EXAMPLE_BEGIN + " ask_path" + chr(10), "ask_path"),
                          "an example whose end marker never printed is read as if it had run")
        self.assertEqual(example_output(EXAMPLE_BEGIN + " ask_path" + chr(10) + "x" + chr(10)
                                        + EXAMPLE_END + " ask_path" + chr(10), "ask_path"), ["x"],
                         "the reader cannot even read back the shape it writes")

    def test_a_document_that_shows_no_example_for_an_entry_yields_none(self):
        """反证：文档少了那一段示例 -> 读法里那一条 entry 的示例不在（不凭空补一段出来）。"""
        example = self.data["examples"] and dict(self.data["examples"])["invoke_operator"]
        stripped = self.data["doc"].replace(chr(10).join(example) + chr(10), "", 1)
        self.assertNotEqual(stripped, self.data["doc"],
                            "this arm changed nothing => it judges nothing")
        self.assertNotIn("invoke_operator", [name for name, _lines in documented_examples(stripped)],
                         "an example the document no longer shows is still handed out to be run")


if __name__ == "__main__":
    unittest.main(verbosity=2)
