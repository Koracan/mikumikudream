#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起**一次**窗口进程：`mmdm_gui --api-json`（那个程序自己的机读出口）。三处调用点
#   是同一条命令行，tests/test_13_gui_shell 的 run_gui 把它们记成一次 —— worker 自己那个计数器读到的
#   就是这个 1（tests/window_ledger.py 的预算表里那一行说清它买的是什么）。
#   为什么现在要它：包内那三份文本是打包那一趟从**窗口那个程序**的出口渲染的（tools/pack_portable.py
#   的 packaged_api_exit），判据这一侧必须读**同一个**出口 —— 读命令行那一份去渲染，包里那三份就少几条
#   算子，而这一族判的是散文与示例，仍然会绿。
#   行为面那一半仍开在一台**没有窗口**的宿主上（`mmdm --session start` 起的 mmdm.exe，它不链 Qt）：
#   那几次宿主启动不占窗口冷启。
"""包内那三份文本说清**你此刻看的是哪一份预览**。

三份文本（SKILL / PYTHON-API / CONTROL-PORT，同一个出口渲染出来的那一份）各自要说清这七件事：

* **分工**：实时预览是编辑时看的那一份（世界带着此刻的状态继续走、不可复现），导出预览是交付与判据
  读的那一份（从起始帧连续跑到你站的那一帧、逐位可复现）。
* **怎么切**：一条算子负责设值（设的是它拿到的那个名字、**不是取反**），窗口的菜单挂同一条算子，
  入口参数 --preview 是开场声明。
* **不认识的名字**：点名拒绝，**不退回缺省**。
* **缺省**：有真窗口且这个平台画得出来的会话缺省实时预览，其余（含无头）缺省导出预览。
* **切到导出那一下**：**同步**重建 + 从起始帧连续跑到你站的那一帧（含预滚），command 答完你才知道
  等的是什么 —— 不是画面静默卡住。
* **编辑语义一致**：同一次编辑在两种模式下写出的字节**逐位相同**，所以实时那份进不了产物。
* **重置物理**：丢弃世界历史、在当前帧重新播种；**不动**动作、**不动**帧号、不进撤销栈；只在实时
  预览下做事。

判据分三层，每层都有自己的反证（喂弄坏的文本 / 弄坏的读数必须红，并点名它比的是哪两样；控制臂先
自证真实读数本来是绿的）：

* **该说的那件事在不在**：每条 claim 要在**同一段**里同时带上（a）那些**名字**（算子名 / 入口
  参数 / 模式那两个取值 —— 这是事实），（b）表达那个意思的说法**之一**（同义词表）。摘掉那一段就
  必须红并点名那条 claim。
* **名字不写第二份**：每一份**渲染出来的文本**里出现的模式名（"<名字> preview"）必须正好是
  --api-json 为那条切换命令声明的那个闭集；那条命令的**名字**也必须从出口取、文本里要点名它。
  出口改名而散文没跟着改（或有散文自己手写第二个名字）⇒ 红，并同时点名文本里那个名字与出口声明的
  那一串。
* **文档里那段示例真的跑**：新的那段示例（读这一格、切两次）从**渲染出来的那一份文档**里读出来、
  **逐字**喂给包装程序的 py，跑在同一台**没有窗口的宿主**的会话上；它印出来的每一行必须正是**这一台会话**自己
  答的那一格（判据另外经端口读一遍同一台会话）与 --api-json 声明的那个名字 —— 印一个常数过不了
  这一关。

读数只来自这一跑自己交出来的东西（渲染出来的三份文本、py 的答案、端口那条会话自己的答案、--api-json
那一块），不读源码。
"""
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

import api_doc            # noqa: E402 —— 三份文本的渲染器（与打包那一趟同一份实现）
import control_port_doc    # noqa: E402
import skill_doc           # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402 —— 那台没有窗口的宿主
from test_13_gui_shell import run_gui   # noqa: E402 —— 「跑一次窗口那个程序」只有这一处实现
import tmp_root            # noqa: E402

TMP = tmp_root.tmp_dir("t118-which-copy")
#: 包形状的一棵树：包装程序自己找路（包根 = 它上一级）靠的就是它。
PACKAGE = os.path.join(TMP, "package")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MCP_FILES = ("mmdm-mcp", "mmdm-mcp.ps1", "mmdm-mcp.py")
#: 这一跑用的会话夹具（仓里那份小的、逐字节可复现的）。
FIXTURE_MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
FIXTURE_MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")

##   票 08：那两段会话示例（连同它们所在的那一节）删了，所以这里没有"从文档里读那一段"的取法了 ——
#   这一跑驱动的预览脚本按**出口那一处声明**拼出来，而文档那一半判的是它的**缺席**
#   （见 deleted_preview_example_problems）。

# ============================ 一层：该说的那件事在不在（与 test_108 同一条规矩）============================

#: 「看的那一份」这一层意思。
LOOK = ("look at", "on screen", "what it shows", "you are looking at", "editing", "the person editing")
#: 「交付与判据读的那一份」这一层意思。
DELIVER = ("deliver", "criteria", "criterion", "judge")
#: 「可复现 / 不可复现」这一层意思。
REPRODUCIBLE = ("reproducib", "bit for bit", "bit-for-bit", "same reading", "same bytes")
#: 「菜单」这一层意思。
MENU = ("menu",)
#: 「设值、不是取反」这一层意思。
SETS = ("set the value", "sets the value", "sets it", "sets that", "set it to", "assign", "sets the mode")
TOGGLES = ("toggle", "invert", "flip", "complement")
#: 「点名拒绝」与「不退回缺省」这两层意思。
REFUSED = ("refused by name", "refused", "rejected", "rejects", "refusal")
UNKNOWN = ("not one of the two", "unknown", "unrecognised", "unrecognized", "a name it does not know",
           "nonsense name")
FALLBACK = ("falling back", "fall back", "fallback", "default")
#: 「缺省按有没有真窗口分」这一层意思。
REAL_WINDOW = ("real window", "real one this platform", "window is a real one", "can actually draw",
               "can draw", "real display", "headless")
DEFAULT = ("opens in", "starts in", "default", "runs unless")
#: 「切到导出是同步的、等一次重放」这一层意思。
SYNCHRONOUS = ("synchronous", "synchronously", "waits", "wait for", "before the command answers",
               "answers when the work is done", "answers when it is done", "comes back when")
REBUILD = ("rebuild", "replay", "runs it from the start frame", "from the start frame")
PREROLL = ("pre-roll", "preroll", "pre roll")
#: 「同一次编辑写同样的字节、实时进不了产物」这一层意思。
SAME_BYTES = ("same bytes", "bit for bit", "bit-for-bit", "identical bytes", "the same bytes")
PRODUCT = ("product", "delivery", "bake", "write back")
NEVER_REACHES = ("never reach", "cannot reach", "does not reach", "never pollute", "cannot pollute",
                 "never touches", "cannot touch")
#: 「重置物理做什么」这一层意思。
DISCARD = ("discard", "history", "reseed", "reseeded", "seed")
MOTION = ("motion",)
NO_UNDO = ("no undo", "not an edit", "undo entry", "undo stack", "leaves no undo")

#: 三份文本各自必须说出的那几件事：一条 claim = (那句话是什么, 那几项要求)。
#: 要求 = ("all", 名字...) 那几串必须都在这一段里；("any", 说法...) 至少一个在（大小写不敏感）。
#: 为什么按段判：一段里说全一句才算说了这件事 —— 名字在一段、意思在另一段，读的人拼不出来。
CLAIMS = (
    ("which copy you are looking at: the export preview is the reproducible one delivery and criteria"
     " read, the real-time preview is the one you look at and is not reproducible",
     (("all", ("real-time", "export")), ("any", LOOK), ("any", DELIVER), ("any", REPRODUCIBLE))),
    ("the switch is the set_preview operator that sets the value it is given (never a toggle), the window's"
     " menu carries the same operator, and --preview declares the mode when the session is opened",
     (("all", ("set_preview", "--preview")), ("any", MENU), ("any", SETS), ("any", TOGGLES))),
    ("a preview name that is not one of the two is refused by name instead of falling back to the"
     " default",
     (("any", REFUSED), ("any", UNKNOWN), ("any", FALLBACK))),
    ("a session whose window is a real one this platform can draw in opens in the real-time preview,"
     " and every other session opens in the export preview",
     (("all", ("real-time", "export")), ("any", REAL_WINDOW), ("any", DEFAULT))),
    ("switching to the export preview synchronously rebuilds the world and runs it from the start"
     " frame to the frame the session stands on, pre-roll included, before the command answers",
     (("all", ("export",)), ("any", SYNCHRONOUS), ("any", REBUILD), ("any", PREROLL))),
    ("the same edit writes the same bytes in both previews, so the real-time preview never reaches"
     " the product delivery reads",
     (("any", SAME_BYTES), ("any", ("edit",)), ("any", PRODUCT), ("any", NEVER_REACHES))),
    ("reset_physics discards the world's history, reseeds it on the frame the session stands on, and"
     " does not touch the motion, does not move the frame number and leaves no undo entry",
     (("all", ("reset_physics",)), ("any", DISCARD), ("any", MOTION), ("any", NO_UNDO))),
)


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def paragraphs(text):
    """一份文本的**段**（空行分开）：一条 claim 只能在**一段**里说全，所以读法是按段切。"""
    out, current = [], []
    for line in str(text).splitlines():
        if line.strip():
            current.append(line)
        elif current:
            out.append("\n".join(current))
            current = []
    if current:
        out.append("\n".join(current))
    return out


def says(paragraph, requirements):
    """这一段是不是把这条 claim 的要求说全了（名字逐字、说法大小写不敏感）。"""
    low = paragraph.lower()
    for kind, items in requirements:
        if kind == "all":
            if not all(str(item).lower() in low for item in items):
                return False
        elif not any(str(item).lower() in low for item in items):
            return False
    return True


def describe(requirements):
    """这条 claim 要什么（判词里逐项点名，红的理由与判的条件读的是同一份数据）。"""
    parts = []
    for kind, items in requirements:
        parts.append("%s of %s" % ("all" if kind == "all" else "any",
                                   ", ".join(repr(item) for item in items)))
    return " + ".join(parts)


def claim_hits(text, requirements):
    """那份文本里说全了这条 claim 的那几段（判据与"它被哪一段说的"那条读数读的是同一个函数）。"""
    return [paragraph for paragraph in paragraphs(text) if says(paragraph, requirements)]


def claim_problems(text, label, claims):
    """那份文本里每一条 claim 有没有在**同一段**里说全 -> [点名的判词]（空 = 全说了）。"""
    problems = []
    for what, requirements in claims:
        if not claim_hits(text, requirements):
            problems.append("%s: nothing in %s says \"%s\" (no paragraph carries %s) - that sentence has"
                            " to be there" % (label, label, what, describe(requirements)))
    return problems


def without_the_claim(text, requirements):
    """把**满足这条 claim 的那几段**整段摘掉（反证臂的注入：判据必须因此红，并点名那条 claim）。"""
    kept = [paragraph for paragraph in paragraphs(text) if not says(paragraph, requirements)]
    return "\n\n".join(kept) + "\n"


# ============================ 二层：名字不写第二份（文本 <-> --api-json）============================

#: 一句英文里会落在 "preview" 前面的那些普通词（不是模式名）。判据只把**其余**的认成模式名。
ORDINARY_BEFORE_PREVIEW = ("a", "an", "the", "this", "that", "which", "one", "any", "each", "every",
                           "another", "other", "no", "both", "same", "first", "second", "next",
                           "previous", "current")
#: "<名字> preview" 那个形状：判据按它把"这份文本用了哪个模式名"读出来。
BEFORE_PREVIEW = re.compile(r"(?<![A-Za-z0-9_-])([A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*) preview\b")


#: 那三份文本**从哪个出口渲染**：打包那一趟读的是**窗口那个程序**（tools/pack_portable.py 的
#: packaged_api_exit —— 它是这一版两层的超集）。判据这一侧读同一个出口，所以"包里那三份说的是这一版
#: 有的东西"在两处是同一句话，而不是两处各自看起来都对。
GUI_EXIT = "mmdm_gui --api-json"


def api_exit():
    """跑一次**窗口那个程序**的出口（离屏；一次窗口冷启）：包内那三份文本都是从它渲染出来的。"""
    proc = run_gui("--api-json")
    if proc.returncode != 0:
        raise AssertionError("%s answered rc=%s: %s" % (GUI_EXIT, proc.returncode, fold(proc.stderr)))
    return json.loads(proc.stdout)


def rendered_texts(payload):
    """包内那三份文本（与打包那一趟同一份渲染器、同一个出口）。"""
    doc = api_doc.api_doc_text(payload)
    return {
        skill_doc.SKILL_DOC_PATH: skill_doc.skill_doc_text(payload, doc),
        api_doc.API_DOC_PATH: doc,
        control_port_doc.CONTROL_PORT_DOC_PATH: control_port_doc.control_port_doc_text(payload),
    }


def switch_command(payload):
    """出口里那一处"两个预览名字"的声明：算子面上那一条切换，收**恰好一个**叫 name 的参数，闭集非空。

    这一处的身份按**形状**认，不按那个字符串：于是"命令改了名 / 闭集少了一个名字"都被
    这一条读法看见（而不是被一份手抄的对照表兜住）。
    """
    found = []
    for entry in payload.get("operators") or []:
        if not isinstance(entry, dict):
            continue
        params = [param for param in (entry.get("params") or []) if isinstance(param, dict)]
        if len(params) != 1 or params[0].get("name") != "name":
            continue
        values = [str(value) for value in (params[0].get("values") or [])]
        if values:
            found.append((str(entry.get("name", "")), values))
    return found


def mode_names_in(text):
    """这份文本里用到的模式名（"<名字> preview" 那个形状里、除普通英文词之外的）。"""
    return sorted({match.group(1) for match in BEFORE_PREVIEW.finditer(str(text))}
                  - set(ORDINARY_BEFORE_PREVIEW))


def mode_name_problems(payload, texts):
    """每一份文本里的模式名 == 出口为那条切换命令声明的那个闭集，而且文本点名那条命令。空 = 一致。

    两个方向都判：文本里有出口没声明的名字 ⇒ 那是散文手抄的第二份名字（出口改名之后它就成了旧的）；
    出口声明的名字文本里一个都没有 ⇒ 文本没跟着出口走。这**一条**就是"这一族不新增第二份真相"。
    """
    found = switch_command(payload)
    if len(found) != 1:
        return ["the exit declares %d operator(s) with exactly one value-taking parameter named"
                " name, expected exactly one (the preview switch): %r" % (len(found), found)]
    command, declared = found[0]
    problems = []
    for path, text in sorted(texts.items()):
        named = mode_names_in(text)
        for name in sorted(set(named) - set(declared)):
            problems.append("%s names the preview %r, which --api-json does not declare for the operator"
                            " command %r (it declares %r): a name may not be written a second time by"
                            " hand" % (path, name, command, declared))
        for name in sorted(set(declared) - set(named)):
            problems.append("%s never names the preview %r that --api-json declares for %r (that text"
                            " names %r): the text has to name both of the two"
                            % (path, name, command, named))
        if command not in text:
            problems.append("%s never names the operator %r that --api-json declares for the"
                            " switch (a text that only describes a switch names nothing)" % (path, command))
    return problems


# ============================ 三层：文档里那段示例原样喂给 py，与端口读数对账 ============================

#   那段脚本自己点名的名字（按**算子面那一句**的写法读：调用方写的就是这一句）。


def stage_package():
    """包形状的一棵树（<TMP>/package/mmdm.exe + mcp/）：包装程序自己找路靠的就是它。"""
    shutil.rmtree(PACKAGE, ignore_errors=True)
    os.makedirs(os.path.join(PACKAGE, "mcp"))
    shutil.copyfile(CLI, os.path.join(PACKAGE, "mmdm.exe"))
    for name in MCP_FILES:
        shutil.copyfile(os.path.join(ROOT, "mcp", name), os.path.join(PACKAGE, "mcp", name))
    return PACKAGE


def py_run(code, data_dir):
    """把一段脚本**原样**（一个字符都不拼不接）喂给包装程序的 py。"""
    env = dict(os.environ)
    for name in list(env):
        if name.startswith("MMDM_") and name != "MMDM_DATA_DIR":
            env.pop(name, None)
    env["MMDM_DATA_DIR"] = data_dir
    return subprocess.run([sys.executable, os.path.join(PACKAGE, "mcp", "mmdm-mcp.py"), "py", code],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=TMP)


def response_of(proc):
    """py 的答案（结尾那个 NUL 是协议的分隔符，不算本体）；不是一份 JSON 对象 -> None。"""
    try:
        return json.loads(proc.stdout.rstrip(bytes([0])).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None




#: 票 08 删掉的那一节：渲染出来的文档里不许再有它（那一族整族删了，判词只能判缺席）。
DELETED_DOC_GROUP = "## Session commands"
#: 一段预览脚本的形状：按名字切一次预览（算子面上那一句）。文档里剩下的示例不该长这样。
SET_PREVIEW_CALL = re.compile(r"invoke_operator\(\s*'set_preview'\s*,\s*name=\s*(['\"])(?P<name>[^'\"]+)\1\s*\)")
#: 这一族判据驱动的脚本的 label（票 08 重锚：它不再指文档里那一节）。
PREVIEW_SCRIPT_LABEL = "the preview script this criterion drives"


def doc_fenced_examples(text):
    """一份文本里**每一个**围栏块的内容（围栏那两行不算，行序原样）—— 判"文档只剩哪几段示例"用。"""
    blocks, current = [], None
    for line in str(text or "").splitlines():
        stripped = line.strip()
        if current is None:
            if stripped.startswith(api_doc.API_DOC_CODE_FENCE):
                current = []
            continue
        if stripped == api_doc.API_DOC_CODE_FENCE:
            blocks.append(current)
            current = None
            continue
        current.append(line)
    return blocks


def preview_example_from_the_declaration(command, declared):
    """那段"读这一格、再按名字切两次"的脚本，按**出口那一处声明**拼出来。

    【票 08 重锚】文档里那一段随被删的那一节一起删了；这一段做的是同一件事（读这一格 → 切 → 再读），
    而且它点名的名字取自声明，不手抄第二份。
    """
    lines = ["import mmdm",
             "print(mmdm.invoke_operator('state')['data']['preview'])"]
    for name in declared:
        lines.append("mmdm.invoke_operator('%s', name=%r)['data']" % (command, name))
        lines.append("print(mmdm.invoke_operator('state')['data']['preview'])")
    return lines


def declared_example_problems(text):
    """文档里每一段围栏块都必须是**声明过的那几段** -> [点名的行]。

    【票 N 重锚】这一族从前数的是"整篇只剩**一段**围栏示例"（票 08 删掉的那一族留下的那一段不许
    回来）。今天文档里声明过的示例不止一段了（模块那一节那两行脚本 + 每条 entry 的用法介绍各一段），
    所以判词换成**逐段对账**：每一段围栏块都必须是那几段之一 —— 被删掉的那一族那段示例照样藏不进来
    （它不属于任何一节，也不长这个形状）。
    """
    declared = []
    module_example = api_doc.api_doc_module_example(text)
    if module_example is not None:
        declared.append(list(module_example))
    for _name, section in sorted(api_doc.api_doc_entry_sections(text).items()):
        if section.get("example"):
            declared.append(list(section["example"]))
    problems = []
    for block in doc_fenced_examples(text):
        if list(block) not in declared:
            problems.append("the document shows a fenced example no section of it declares: %r"
                            % (block,))
    return problems

def deleted_preview_example_problems(text):
    """票 08 删掉的那一节（连同那段预览脚本）在渲染出来的文档里**不许留下痕迹**；留下 -> 点名。

    那一族整族删了，所以判词只能判它的缺席：① 没有那一节的 `##` 标题；② 每一段围栏示例都必须是
    文档**声明过**的那几段（模块那一节那两行脚本 + 每条 entry 的用法介绍各一段）；③ 声明过的那几段
    里没有一段会切预览（会切预览的那一段正是被删掉的那一段）。
    """
    problems = []
    headings = [line.strip() for line in str(text or "").splitlines()
                if line.strip().startswith(api_doc.API_DOC_GROUP_PREFIX)]
    if DELETED_DOC_GROUP in headings:
        problems.append("the document still renders the deleted group %r" % DELETED_DOC_GROUP)
    problems += declared_example_problems(text)
    for block in doc_fenced_examples(text):
        if SET_PREVIEW_CALL.search(chr(10).join(block)):
            problems.append("a fenced example in the document still switches the preview: %r" % (block,))
    return problems


def example_problems(label, proc):
    """一段示例经 py 跑一遍的判词：判定是、没有 traceback、真的跑在一个会话上。"""
    blob = fold(proc.stdout.decode("utf-8", "replace") + " / " + proc.stderr.decode("utf-8", "replace"))
    response = response_of(proc)
    problems = []
    if proc.returncode != 0:
        problems.append("%s: the documented example did not run under py (rc=%s): %s"
                        % (label, proc.returncode, blob))
    if response is None:
        problems.append("%s: py answered no JSON object at all: %s" % (label, blob))
        return problems
    if response.get("exit_code") != 0:
        problems.append("%s: the documented example is not a judged-yes run (exit_code=%r): %s"
                        % (label, response.get("exit_code"), blob))
    if response.get("refused"):
        problems.append("%s: the documented example was refused: %s" % (label, blob))
    if str(response.get("traceback") or "").strip():
        problems.append("%s: the documented example came back with a traceback: %s" % (label, blob))
    state = response.get("state") or {}
    if state.get("has_session") is not True:
        problems.append("%s: the documented example did not run in a session (has_session=%r): %s"
                        % (label, state.get("has_session"), blob))
    return problems


def printed_lines(response):
    """py 那一声里脚本自己印出来的那些行（行序原样；空行不算）。"""
    return [line.strip() for line in str(response.get("text") or "").splitlines() if line.strip()]


def named_switches(example):
    """那段示例自己点名的那些模式名（行序原样：它第一次切到哪个、第二次切到哪个）。"""
    return [match.group("name") for match in SET_PREVIEW_CALL.finditer("\n".join(example or []))]


def example_reading_problems(label, printed, before_cell, switches, after_cell, declared):
    """示例印出来的每一行 == 这一台会话自己的读数 / 出口声明的那个名字。空 = 一致。

    对账的**两样**（判词里都要点名）：这一台会话自己答的那一格（端口那条 run_script 答案读的，
    读在示例跑之前与跑之后各一次），以及 --api-json 为那条切换命令声明的那个闭集。
    """
    wanted = [before_cell] + list(switches)
    problems = []
    if len(printed) != len(wanted):
        return ["%s: the example printed %d line(s), %r; the cell this session stands in and the %d"
                " switch(es) it makes read %d line(s)" % (label, len(printed), printed, len(switches),
                                                          len(wanted))]
    for index, (got, want) in enumerate(zip(printed, wanted)):
        if got != want:
            problems.append("%s: line %d the example printed is %r, and %s is %r"
                            % (label, index + 1, got,
                               "the port's own reading of the cell this session stands in" if index == 0
                               else "--api-json's declared preview name for a switch the example makes",
                               want))
    for name in switches:
        if name not in declared:
            problems.append("%s: the example switches to the preview %r, which --api-json does not"
                            " declare for that command (it declares %r)" % (label, name, declared))
    if switches and printed and printed[-1] != after_cell:
        problems.append("%s: after the example ran, the port reads the cell %r and the example's last"
                        " line says %r (that is its own switch)" % (label, after_cell, printed[-1]))
    return problems


def another_preview_name(payload):
    """一个**出口没有声明**的、像模式名的名字（反证臂用：文本里手写第二份名字就是它）。"""
    declared = set()
    for _command, values in switch_command(payload):
        declared |= set(values)
    for candidate in ("live", "realtime", "realtime-preview", "export-preview", "instant", "replay"):
        if candidate not in declared:
            return candidate
    raise AssertionError("every candidate name is declared by that export: %r" % sorted(declared))


# ============================ 文本那一层：三份文本各自说清那七件事 ============================


class TheThreeTextsSayWhichCopyTest(unittest.TestCase):
    """三份文本各自说全那七件事；摘掉那一段必须红（反证臂在同一个模块里）。"""

    @classmethod
    def setUpClass(cls):
        cls.payload = api_exit()
        cls.texts = rendered_texts(cls.payload)

    def test_the_readings_are_not_empty(self):
        """控制组：三份文本都读到了东西、claim 表非空 —— 否则下面几条会变成空转。"""
        self.assertEqual(len(self.texts), 3,
                         "the three texts of the package did not all render: %r" % sorted(self.texts))
        for path, text in sorted(self.texts.items()):
            with self.subTest(path=path):
                self.assertGreater(len(text.splitlines()), 5, "%s rendered as an empty thing" % path)
        self.assertGreaterEqual(len(CLAIMS), 7, "the claim table lost an entry: %r" % (CLAIMS,))

    def test_every_claim_is_said_in_every_one_of_the_three_texts(self):
        problems = []
        for path, text in sorted(self.texts.items()):
            found = paragraphs(text)
            print("[T118] %s: %d line(s), %d paragraph(s)" % (path, len(text.splitlines()), len(found)))
            for what, requirements in CLAIMS:
                hits = claim_hits(text, requirements)
                print("[T118]   %-4s %s <- %s" % (len(hits) and "ok" or "MISS", what,
                                                 fold(hits[0], 96) if hits else "(no paragraph says it)"))
                if not hits:
                    problems.append("%s: nothing in %s says \"%s\" (no paragraph carries %s) - that"
                                    " sentence has to be there"
                                    % (path, path, what, describe(requirements)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_taking_the_sentence_out_turns_that_criterion_red_and_names_the_claim(self):
        """反证臂（常驻）：每一条 claim × 每一份文本，把那一段摘掉之后判据必须红并点名那条 claim。

        控制臂先自证：没摘之前那份文本本来是绿的 —— 否则这一臂判的是别的东西。
        """
        for path, text in sorted(self.texts.items()):
            self.assertEqual(claim_problems(text, path, CLAIMS), [],
                             "the control arm is red to begin with: %s" % path)
            for what, requirements in CLAIMS:
                with self.subTest(path=path, claim=what):
                    trimmed = without_the_claim(text, requirements)
                    self.assertNotEqual(trimmed, text,
                                        "this injection dropped no paragraph => it judges nothing (%s / %s)"
                                        % (path, what))
                    problems = claim_problems(trimmed, path, CLAIMS)
                    self.assertIn(what, "\n".join(problems),
                                  "after that sentence was taken out the criterion has to name the claim"
                                  " %r: %s" % (what, "\n".join(problems) or "(no problem at all)"))


# ============================ 名字那一层：文本里的模式名 == 出口声明的那一处 ============================


class TheNamesComeFromTheOneDeclarationTest(unittest.TestCase):
    """每一份渲染出来的文本里的模式名与切换命令名，都必须是 --api-json 那一处声明的。"""

    @classmethod
    def setUpClass(cls):
        cls.payload = api_exit()
        cls.texts = rendered_texts(cls.payload)
        cls.command, cls.declared = cls.one_declaration(cls.payload)
        for path, text in sorted(cls.texts.items()):
            print("[T118] %s names the previews %s" % (path, mode_names_in(text)))
        print("[T118] --api-json declares one switch: %s -> %r" % (cls.command, cls.declared))

    @classmethod
    def one_declaration(cls, payload):
        found = switch_command(payload)
        if len(found) != 1:
            raise AssertionError("the exit declares %d preview switches: %r" % (len(found), found))
        return found[0]

    def test_the_two_names_in_the_three_texts_are_the_declared_closed_set(self):
        self.assertEqual(sorted(self.declared), sorted(set(self.declared)),
                         "the declared closed set carries a duplicate name: %r" % (self.declared,))
        self.assertEqual(len(self.declared), 2,
                         "the declared closed set is not two names: %r" % (self.declared,))
        problems = mode_name_problems(self.payload, self.texts)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_name_the_export_does_not_declare_turns_that_criterion_red(self):
        """反证臂（弄坏的文本）：往一份文本里塞一个出口没声明的模式名 ⇒ 红并点名那两样。"""
        control = mode_name_problems(self.payload, self.texts)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        bogus = another_preview_name(self.payload)
        broken = dict(self.texts)
        broken[api_doc.API_DOC_PATH] = (broken[api_doc.API_DOC_PATH]
                                        + chr(10) + "The " + bogus + " preview is the one nobody declared." + chr(10))
        problems = mode_name_problems(self.payload, broken)
        self.assertTrue(problems, "a text that names %r (which the export does not declare) is still"
                                  " judged as fine" % bogus)
        joined = "\n".join(problems)
        self.assertIn(bogus, joined, "the red has to name the name the text wrote: %s" % joined)
        self.assertIn(self.command, joined, "the red has to name the declaration it compared with: %s" % joined)

    def test_a_name_the_export_renames_turns_that_criterion_red(self):
        """反证臂（弄坏的读数）：出口把那个名字改了、文本没跟着 ⇒ 红并点名旧的与新的。"""
        control = mode_name_problems(self.payload, self.texts)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        bogus = another_preview_name(self.payload)
        renamed = json.loads(json.dumps(self.payload))
        for entry in renamed["operators"]:
            for param in entry.get("params") or []:
                if isinstance(param, dict) and isinstance(param.get("values"), list):
                    param["values"] = [bogus if str(value) in self.declared else value
                                       for value in param["values"]]
        problems = mode_name_problems(renamed, rendered_texts(renamed))
        self.assertTrue(problems, "an export that renamed a preview and texts that still write the old"
                                  " name are still judged as fine")
        joined = "\n".join(problems)
        self.assertIn(bogus, joined, "the red has to name the name the export now declares: %s" % joined)
        for old in self.declared:
            self.assertIn(old, joined, "the red has to name the old name %r the text still writes: %s"
                          % (old, joined))

    def test_a_switch_command_with_another_name_turns_that_criterion_red(self):
        """反证臂：出口把那条命令改了名、文本没跟着 ⇒ 红并同时点名两个命令名。"""
        control = mode_name_problems(self.payload, self.texts)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        renamed = json.loads(json.dumps(self.payload))
        for entry in renamed["operators"]:
            if entry.get("name") == self.command:
                entry["name"] = self.command + "-renamed"
        problems = mode_name_problems(renamed, rendered_texts(renamed))
        self.assertTrue(problems, "an export that renamed the switch command and texts that still name"
                                  " the old one are still judged as fine")
        joined = "\n".join(problems)
        self.assertIn(self.command, joined, "the red has to name the command the text still writes: %s" % joined)
        self.assertIn(self.command + "-renamed", joined,
                      "the red has to name the command the export now declares: %s" % joined)


# ============================ 示例那一层：文档里那段示例跑在这台会话上 ============================


class TheDocumentedPreviewExampleRunsOnTheLiveSessionTest(unittest.TestCase):
    """那段"读这一格、切两次"的示例**逐字**喂给 py，跑在一台真的**没有窗口的宿主**的会话上；与端口读数对账。"""

    @classmethod
    def setUpClass(cls):
        stage_package()
        cls.payload = api_exit()
        cls.command, cls.declared = TheNamesComeFromTheOneDeclarationTest.one_declaration(cls.payload)
        cls.doc = api_doc.api_doc_text(cls.payload)
        cls.example = preview_example_from_the_declaration(cls.command, cls.declared)
        cls.switches = named_switches(cls.example)
        cls.port = PortOnAHostWithNoWindow(label="t118-docs")
        if cls.port.port is None:
            raise AssertionError("that host opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % FIXTURE_MODEL),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % FIXTURE_MOTION)):
            answer = cls.run_script(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        #   先经端口把这一格设到那个**声明过的**名字上：示例印的第一行因此必须是这一台会话此刻
        #   那一格（印一个常数过不了），而那个名字是从出口取的、不是这里手写的。
        switched = cls.run_script("mmdm.invoke_operator('set_preview', name=%r)['data']" % cls.declared[-1])
        if not switched.get("ok"):
            raise AssertionError("the port could not switch the session: %s" % fold(json.dumps(switched)))
        cls.before = cls.cell_of(cls.run_script("mmdm.invoke_operator('state')['data']"))
        proc = py_run(cls.verbatim(cls.example), cls.port.data)
        cls.example_problems = example_problems(PREVIEW_SCRIPT_LABEL, proc)
        cls.response = response_of(proc)
        cls.printed = printed_lines(cls.response)
        cls.after = cls.cell_of(cls.run_script("mmdm.invoke_operator('state')['data']"))
        print("[T118] --api-json declares one switch: %s -> %r" % (cls.command, cls.declared))
        print("[T118] the example the document shows : %r" % (cls.example,))
        print("[T118] this session answers %r before the example and %r after it"
              % (cls.before, cls.after))
        print("[T118] the example printed: %r" % (cls.printed,))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def run_script(cls, code):
        return cls.port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def cell_of(cls, answer):
        """经端口**直接**读一次这一格（不是从文档里读的：两份读数各自来一处）。"""
        state = answer.get("state") or {}
        return str(state.get("preview") or "")

    @classmethod
    def verbatim(cls, lines):
        """文档里那一段的每一行原样接回去（末尾补一个换行 —— 那是脚本文件的常规收尾）。"""
        return chr(10).join(list(lines)) + chr(10)

    def test_the_document_shows_the_module_example_and_no_deleted_preview_script(self):
        #   控制组：`## The module` 那一段（两行脚本）还在、读得出来；而票 08 删掉的那一节里那段
        #   预览脚本不许再有痕迹 —— 那一族整族删了，所以这是判缺席的判词（标题与那一段示例都不在）。
        module = api_doc.api_doc_module_example(self.doc)
        self.assertIsNotNone(module, "the document shows no fenced example under %r"
                             % api_doc.API_DOC_ENTRIES_HEADING)
        self.assertEqual(len(module), 2,
                         "the example under %r is not the two-line script it says it is: %r"
                         % (api_doc.API_DOC_ENTRIES_HEADING, module))
        problems = deleted_preview_example_problems(self.doc)
        self.assertEqual(problems, [], "the deleted section left a trace in the document: %s"
                         % "; ".join(problems))
        #   这一跑驱动的脚本仍然是一段真的脚本、真的会切（它在文档里没有了，判词这一半判的就是它）。
        self.assertGreaterEqual(len(self.example), 5,
                                "the preview script is not a script: %r" % (self.example,))
        self.assertEqual(self.example[0], "import mmdm",
                         "the preview script does not start the way every script does: %r"
                         % (self.example,))
        self.assertGreaterEqual(len(self.switches), 2,
                                "the preview script does not switch at all: %r" % (self.example,))

    def test_a_document_that_still_shows_the_preview_script_is_red_and_names_it(self):
        """反证臂（常驻）：同一份判词喂给一份"那一节连同那段预览脚本都还在"的文本必须红并点名它。"""
        tail = chr(10).join([DELETED_DOC_GROUP, "", "### set_preview", "",
                             api_doc.API_DOC_CODE_FENCE_LANG]
                            + list(self.example) + [api_doc.API_DOC_CODE_FENCE, ""])
        problems = deleted_preview_example_problems(self.doc.rstrip() + chr(10) + chr(10) + tail)
        print("[T118] the counter-proof arm (a document that still shows that script): %s"
              % fold("; ".join(problems)))
        self.assertNotEqual(problems, [], "a document that still shows the deleted script passed => this"
                                          " criterion cannot tell the two apart")
        joined = chr(10).join(problems)
        self.assertIn(DELETED_DOC_GROUP, joined, fold(joined))
    def test_the_example_runs_and_prints_the_cells_this_session_really_answers(self):
        self.assertEqual(self.example_problems, [], "\n".join(self.example_problems))
        problems = example_reading_problems(PREVIEW_SCRIPT_LABEL, self.printed, self.before,
                                            self.switches, self.after, self.declared)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_printing_of_another_cell_turns_that_criterion_red(self):
        """反证臂（弄坏的读数）：把第一行换成别的格 ⇒ 红并同时点名它印的与端口读到的。"""
        control = example_reading_problems(PREVIEW_SCRIPT_LABEL, self.printed, self.before,
                                           self.switches, self.after, self.declared)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        wrong = list(self.printed)
        wrong[0] = self.declared[0] if wrong[0] != self.declared[0] else self.declared[-1]
        problems = example_reading_problems(PREVIEW_SCRIPT_LABEL, wrong, self.before,
                                            self.switches, self.after, self.declared)
        self.assertTrue(problems, "an example whose first line is not this session's cell is still judged"
                                  " as fine")
        joined = "\n".join(problems)
        self.assertIn(wrong[0], joined, "the red has to name what it printed: %s" % joined)
        self.assertIn(self.before, joined, "the red has to name what the port read: %s" % joined)

    def test_an_example_that_reads_a_constant_turns_that_criterion_red(self):
        """反证臂（弄坏的文本）：示例第一行印常数（不是这一格）⇒ 同一条判据必须红并点名两样。"""
        control = example_reading_problems(PREVIEW_SCRIPT_LABEL, self.printed, self.before,
                                           self.switches, self.after, self.declared)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        broken = list(self.example)
        for index, line in enumerate(broken):
            if line.startswith("print("):
                broken[index] = "print(%r)" % (self.declared[0],)
                break
        proc = py_run(self.verbatim(broken), self.port.data)
        blob = fold(proc.stdout.decode("utf-8", "replace") + " / "
                    + proc.stderr.decode("utf-8", "replace"))
        self.assertEqual(example_problems(PREVIEW_SCRIPT_LABEL, proc), [],
                         "the doctored example did not even run: %s" % blob)
        problems = example_reading_problems(PREVIEW_SCRIPT_LABEL, printed_lines(response_of(proc)),
                                            self.before, self.switches, self.after, self.declared)
        self.assertTrue(problems, "an example that prints a constant instead of this session's cell is"
                                  " still judged as fine")
        joined = "\n".join(problems)
        self.assertIn(self.declared[0], joined, "the red has to name what it printed: %s" % joined)
        self.assertIn(self.before, joined, "the red has to name what the port read: %s" % joined)

    def test_an_example_that_switches_nowhere_turns_that_criterion_red(self):
        """反证臂（弄坏的文本）：把某个 set_preview 换成别的名字 ⇒ 那条判据必须红并点名它。"""
        control = example_reading_problems(PREVIEW_SCRIPT_LABEL, self.printed, self.before,
                                           self.switches, self.after, self.declared)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        bogus = another_preview_name(self.payload)
        replacement = "mmdm.invoke_operator('set_preview', name=%r)['data']" % bogus
        doctored = [SET_PREVIEW_CALL.sub(lambda _match: replacement, line) for line in self.example]
        problems = example_reading_problems(PREVIEW_SCRIPT_LABEL, self.printed, self.before,
                                            named_switches(doctored), self.after, self.declared)
        self.assertTrue(problems, "an example that switches to a name the export does not declare is still"
                                  " judged as fine")
        self.assertIn(bogus, "\n".join(problems),
                      "the red has to name the name it switched to: %s" % "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
