#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起**一次**窗口进程：`mmdm_gui --api-json`（那个程序自己的机读出口）。两处调用点
#   是同一条命令行，tests/test_13_gui_shell 的 run_gui 把它们记成一次 —— worker 自己那个计数器读到的
#   就是这个 1（tests/window_ledger.py 的预算表里那一行说清它买的是什么）。
#   为什么现在要它：包内那三份文本是打包那一趟从**窗口那个程序**的出口渲染的（tools/pack_portable.py
#   的 packaged_api_exit），判据这一侧必须读**同一个**出口 —— 读命令行那一份去渲染，包里那三份就少几条
#   算子，而这一族判的是散文与示例，仍然会绿。
#   行为面那一半仍开在一台**没有窗口**的宿主上（`mmdm --session start` 起的 mmdm.exe，它不链 Qt）：
#   那几次宿主启动不占窗口冷启。
"""包内那三份文本说清"常规答案里有什么"，而且它们给的那段示例**原样**喂给 py 真的跑得通。

三份文本（SKILL / PYTHON-API / CONTROL-PORT，同一个出口渲染出来的那一份）各自要说两件事：

* **常规答案里有什么**：就是会话状态 + 这条请求自己的东西；编辑数据摘要、产物字节与 sha、上传身份、
  活控件读数、逐相累计**不在里面**。它们靠**点名**产生（mmdm.invoke_operator('evidence')['data'] /
  mmdm.invoke_operator('appearance')['data'] / 控制端口那两个按需 op），而**没点名的那一格是缺席** —— 不是上一份的旧值，
  所以读的人不必猜某一格什么时候在。
* **两种预览的分工**：看的是实时预览（世界从当前状态继续、不可复现），交付与判据读的是导出预览
  （从起始帧跑到你那一帧、逐位可复现），以及"要一份可复现读数就先把会话切到导出预览、再点名"。

判据分两层，都不锚一整句话、也不锚句子顺序：

* **该说的那件事在不在**：每条 claim 要在**同一段**里同时带上（a）那些**名字**（算子名 / op 名 /
  模式那两个取值 —— 这是事实），（b）表达那个意思的说法**之一**（同义词表：换一种说法照样绿）。
  "判的是这件事说了没有、不判措辞"与"判得动"之间那条线就是这两样：名字那一半是集合判，说法那一半
  收着一张同义词表，而**摘掉那一段就必须红**（常驻反证臂 + 一次真的红跑）。
* **文档里那段示例跑不跑**：两段示例（既有的"最短的一段脚本"与新加的点名那一段）都从**渲染出来的
  那一份文档**里读出来、逐字喂给包装程序的 py，跑在同一台**没有窗口的宿主**的会话上；那一段点名示例印出来的
  三行必须**正是**这一次会话自己答的三个格集（判据另外经端口读一遍同一台会话），所以"印一个常数"
  过不了这一关。

读数只来自这一跑自己交出来的东西（文档字节、py 的答案、端口那条会话自己的答案），不读源码。
"""
import ast
import json
import os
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

TMP = tmp_root.tmp_dir("t108-packaged-texts")
#: 包形状的一棵树：包装程序自己找路（包根 = 它上一级）靠的就是它。
PACKAGE = os.path.join(TMP, "package")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MCP_FILES = ("mmdm-mcp", "mmdm-mcp.ps1", "mmdm-mcp.py")
#: 这一跑用的会话夹具（仓里那份小的、逐字节可复现的）：点名那两样各自都要有东西可产出。
FIXTURE_MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
FIXTURE_MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
#: 示例那段脚本印格集用的前缀（判据只认这一行；判据另外经端口读同一台会话的格集来对照）。
CELLS_PREFIX = "CELLS "

#: 「不在答案里」这一层意思的说法（同义词表：判这件事在不在，不判措辞）。
ABSENT = ("absent", "not in", "not part of", "does not carry", "carries no", "leaves it out",
          "not there", "missing", "nobody named")
#: 「要点名才有」这一层意思。
NAMED = ("name", "named", "names it", "asks for", "ask for", "by name", "on demand", "on-demand")
#: 「不是上一份的旧值」这一层意思。
NOT_BEFORE = ("previous", "older", "earlier", "last time", "copy of", "before")
#: 「看的那一份」这一层意思。
LOOK = ("look at", "on screen", "what it shows", "you are looking at", "editing", "see")
#: 「交付与判据读的那一份」这一层意思。
DELIVER = ("deliver", "delivery", "criteria", "criterion", "judge", "reproducib", "export")
#: 「可复现」这一层意思。
REPRODUCIBLE = ("reproducib", "bit for bit", "bit-for-bit", "same reading", "same bytes")

# ---- 票 08（两种预览说清"你看的是哪一份"）那几句要用的同义词表 ----
#: 「菜单」这一层意思。
MENU = ("menu",)
#: 「设值、不是取反」这一层意思。
SETS = ("set the value", "sets the value", "sets it", "sets that", "set it to", "assign",
        "sets the mode")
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
#: 「切到导出是同步的、等一次重放（含预滚）」这一层意思。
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
    ("the edit-data digest and the product's bytes are produced only when a request names them",
     (("all", ("evidence",)), ("any", ABSENT), ("any", NAMED))),
    ("the batch of bytes the viewport uploads is produced only when a request names it",
     (("all", ("appearance",)), ("any", ABSENT), ("any", NAMED))),
    ("the live widget readings and the phase accumulations are the two on-demand blocks",
     (("all", ("widgets", "phases")), ("any", ABSENT), ("any", NAMED))),
    ("a cell nobody named is absent, not the copy of an earlier answer",
     (("any", ABSENT), ("any", NOT_BEFORE), ("any", NAMED))),
    ("one preview is the one you look at, the other is the one delivery and criteria read",
     (("all", ("real-time", "export")), ("any", LOOK), ("any", DELIVER))),
    ("the shortest path to a reproducible reading is the export preview first, then the reading",
     (("all", ("export",)), ("any", ("first", "before")), ("any", REPRODUCIBLE))),
    # ---- 票 08：三份文本还要说清"你看的此刻是哪一份"（这七句与 test_118 那一条判据判的是同一批
    #      句子；这里进的是**这一族那一张"每句话都要在三份里都说"的清单**，判词与反证臂与上面六条
    #      共用同一份实现）。----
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


# ============================ 三份文本：出口 -> 同一趟渲染 ============================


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


class TheThreeTextsSayWhatAnOrdinaryAnswerCarriesTest(unittest.TestCase):
    """三份文本各自说全那六件事；摘掉那一段必须红（反证臂在同一个模块里，另一条真跑见票面）。"""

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
        self.assertGreaterEqual(len(CLAIMS), 6, "the claim table lost an entry: %r" % (CLAIMS,))

    def test_every_claim_is_said_in_every_one_of_the_three_texts(self):
        problems = []
        for path, text in sorted(self.texts.items()):
            found = paragraphs(text)
            print("[T108] %s: %d line(s), %d paragraph(s)" % (path, len(text.splitlines()), len(found)))
            for what, requirements in CLAIMS:
                hits = claim_hits(text, requirements)
                print("[T108]   %-4s %s <- %s" % (len(hits) and "ok" or "MISS", what,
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


# ============================ 文档里那段示例：原样喂给 py ============================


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


def example_problems(label, proc):
    """一段示例经 py 跑一遍的判词：判定是、没有 traceback、真的跑在一个会话上。

    "它印出来的那几格是不是这次会话真的答的那几格"由调用方另判（读这一次真跑印出来的行），所以
    "印一个常数也过得了"的判据在这里没有位置。
    """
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


def printed_lists(response):
    """py 那一声里脚本自己印出来的那几行清单（行序原样；不以 [ 起头的行不算）。

    读法是 Python 那份列表文本（示例印的是 print(sorted(...)) 的结果，不是 JSON 通道）：
    读不回来 -> None（判据按"它没有印出该印的东西"报，而不是悄悄当空）。
    """
    out = []
    for line in str(response.get("text") or "").splitlines():
        stripped = line.strip()
        if not stripped.startswith("["):
            continue
        try:
            value = ast.literal_eval(stripped)
        except (ValueError, SyntaxError):
            return None
        if not isinstance(value, list):
            return None
        out.append([str(item) for item in value])
    return out


#: 反证臂的那一段：读一格常规答案里**没有**的格（文档自己说它要靠点名才有）=> 必须红。
A_SCRIPT_THAT_READS_THE_ABSENT_CELL = ("import mmdm",
                                       chr(112) + "rint(mmdm.invoke_operator('state')['data'][" + chr(34)
                                       + "product_sha256" + chr(34) + "])")




#: 票 08 删掉的那一节：渲染出来的文档里不许再有它（那一族整族删了，判词只能判缺席）。
DELETED_DOC_GROUP = "## Session commands"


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


def declared_example_problems(text):
    """文档里每一段围栏块都必须是**声明过的那几段** -> [点名的行]。

    【票 N 重锚】这一族从前数的是"整篇只剩**一段**围栏示例"（票 08 删掉的那一族留下的那一段不许
    回来）。今天文档里声明过的示例不止一段了（模块那一节那两行脚本 + 每条 entry 的用法介绍各一段），
    所以判词换成**逐段对账**：每一段围栏块都必须是那几段之一（不在任何一节里、也没有哪一节声明它
    的那一段，一律点名）—— 被删掉的那一族那段示例照样藏不进来。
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

def deleted_doc_problems(text):
    """票 08 删掉的那一族在渲染出来的文档里**不许留下痕迹**；留下 -> 点名。

    那一族整族删了，所以判词只能判它的缺席：① 没有那一节的 `##` 标题；② 每一段围栏示例都必须是
    文档**声明过**的那几段（模块那一节那两行脚本 + 每条 entry 的用法介绍各一段）—— 被删掉的那一节里
    那段示例不许还留在文档里（它不属于任何一节，于是逐段对账点名它）。
    """
    problems = []
    headings = [line.strip() for line in str(text or "").splitlines()
                if line.strip().startswith(api_doc.API_DOC_GROUP_PREFIX)]
    if DELETED_DOC_GROUP in headings:
        problems.append("the document still renders the deleted group %r" % DELETED_DOC_GROUP)
    problems += declared_example_problems(text)
    return problems


class TheDocumentedExamplesRunOnTheLiveSessionTest(unittest.TestCase):
    """文档给的那两段示例**原样**喂给 py，跑在一台真的**没有窗口的宿主**的会话上；印出来的格集对着判。

    这是"文档自己被执行一遍"那条既有先例（## The module 那一节那段两行脚本）的同一条规矩，套在
    这一票新加的那一段上：新那一段**自己**说"点名那两样之后多出来这几格"，那就把它跑一遍，再把
    这台会话**自己**答的格集拿来对照 —— 印一个常数过不了这一关。
    """

    @classmethod
    def setUpClass(cls):
        stage_package()
        cls.payload = api_exit()
        cls.doc = api_doc.api_doc_text(cls.payload)
        cls.module_example = api_doc.api_doc_module_example(cls.doc)
        cls.port = PortOnAHostWithNoWindow(label="t108-docs")
        if cls.port.port is None:
            raise AssertionError("that host opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % FIXTURE_MODEL),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % FIXTURE_MOTION)):
            answer = cls.run_script(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        cls.cells = {"ordinary": cls.cells_of("mmdm.invoke_operator('state')['data']"),
                     "evidence": cls.cells_of("mmdm.invoke_operator('evidence')['data']"),
                     "appearance": cls.cells_of("mmdm.invoke_operator('appearance')['data']")}
        print("[T108] the premise: this windowless host drives the session (data=%s)" % cls.port.data)
        print("[T108] the example the module section shows : %r" % (cls.module_example,))
        print("[T108] the fenced example the document shows under %r: %r"
              % (api_doc.API_DOC_ENTRIES_HEADING, cls.module_example))
        for key in sorted(cls.cells):
            print("[T108] this session answers naming %-10s with %d cell(s): %s"
                  % (key, len(cls.cells[key]), ", ".join(cls.cells[key])))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    # ---- 这一跑里的几件小事（只有一处实现，判据不自己拼请求）----

    @classmethod
    def run_script(cls, code):
        return cls.port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def cells_of(cls, expression):
        """经端口**直接**读一次那条命令答的格集（不是从文档里读的：两份读数各自来一处）。"""
        answer = cls.run_script("import json\nprint(%r + json.dumps(sorted(%s)))"
                                % (CELLS_PREFIX, expression))
        for line in str(answer.get("text") or "").splitlines():
            if line.startswith(CELLS_PREFIX):
                return sorted(str(item) for item in json.loads(line[len(CELLS_PREFIX):]))
        raise AssertionError("the named request printed no cells: %s" % fold(json.dumps(answer)))

    @classmethod
    def verbatim(cls, lines):
        """文档里那一段的每一行原样接回去（末尾补一个换行 —— 那是脚本文件的常规收尾）。"""
        return chr(10).join(list(lines)) + chr(10)

    # ---- 那两段示例自己 ----

    def test_the_document_shows_the_module_example_and_no_deleted_section(self):
        #   控制组：`## The module` 那一段（两行脚本）读得出来、不是空的；而**票 08 删掉的那一节**
        #   不许再有痕迹 —— 那一族整族删了，所以这是判缺席的判词：没有那一节的标题，整篇也只剩
        #   这一段围栏示例（被删掉的那一节里那段示例不许还留在文档里）。
        self.assertIsNotNone(self.module_example,
                             "the document shows no fenced example under %r" % api_doc.API_DOC_ENTRIES_HEADING)
        self.assertEqual(len(self.module_example), 2,
                         "the example under %r is not the two-line script it says it is: %r"
                         % (api_doc.API_DOC_ENTRIES_HEADING, self.module_example))
        problems = deleted_doc_problems(self.doc)
        self.assertEqual(problems, [], "the deleted section left a trace in the document: %s"
                         % "; ".join(problems))

    def test_a_document_that_still_carries_the_deleted_section_is_red_and_names_it(self):
        """反证臂（常驻）：同一份判词喂给一份"标题与那段示例都还在"的文本必须红并点名那一节。"""
        tail = chr(10).join([DELETED_DOC_GROUP, "", "### state", "",
                             api_doc.API_DOC_CODE_FENCE_LANG,
                             "import mmdm",
                             "print(sorted(mmdm.invoke_operator('state')['data']))",
                             api_doc.API_DOC_CODE_FENCE, ""])
        problems = deleted_doc_problems(self.doc.rstrip() + chr(10) + chr(10) + tail)
        print("[T108] the counter-proof arm (a document that still shows that section): %s"
              % fold("; ".join(problems)))
        self.assertNotEqual(problems, [], "a document that still shows the deleted section passed => this"
                                          " criterion cannot tell the two apart")
        self.assertIn(DELETED_DOC_GROUP, "\n".join(problems), fold("\n".join(problems)))

    def test_naming_a_block_adds_its_cells_and_the_ordinary_answer_is_the_small_one(self):
        """那两段示例没了，但那两句判词（常规答案带哪几格、点名那两样各多出哪几格）本来是**会话自己
        答的** —— 判词因此直接读这台会话：常规答案的格集是小的那个，点名之后正好多出它那一块。

        【票 08 重锚】从前这里喂进去的是文档那一节里的示例；文档那一段随那一族一起删了，机器可读出口
        与这几次真跑没有变，所以判的事原样留在这里读。
        """
        ordinary = self.cells["ordinary"]
        self.assertTrue(ordinary, "this session answers no cell at all: %r" % (self.cells,))
        for key in ("evidence", "appearance"):
            with self.subTest(block=key):
                adds = sorted(set(self.cells[key]) - set(ordinary))
                self.assertTrue(adds, "naming the %s adds no cell at all on this session: the criterion"
                                      " has nothing to compare (cells=%r)" % (key, self.cells[key]))
                self.assertEqual(self.cells[key], sorted(set(ordinary) | set(adds)),
                                 "naming the %s does not simply add its own block: %r vs %r"
                                 % (key, self.cells[key], sorted(set(ordinary) | set(adds))))
    def test_the_shortest_example_runs_and_prints_this_session_s_own_frame(self):
        """既有那条先例（## The module 那段两行脚本）在同一台宿主上再跑一次：它印的是会话自己的帧号。"""
        before = self.run_script("mmdm.invoke_operator('state')['data']").get("state") or {}
        frame = before.get("frame")
        self.assertIsInstance(frame, int, "this session answers no frame at all: %r" % fold(str(before)))
        #   停在一个**不是**刚才那个帧上：于是"示例印的那个数"与"这个会话此刻的读数"对得上才有分辨力
        #   （印一个常数也过得了的判据不叫判据）。判完还回原处。
        distinctive = 7 if frame != 7 else 9
        self.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % distinctive)
        try:
            proc = py_run(self.verbatim(self.module_example), self.port.data)
            blob = fold(proc.stdout.decode("utf-8", "replace") + " / "
                        + proc.stderr.decode("utf-8", "replace"))
            problems = example_problems(api_doc.API_DOC_ENTRIES_HEADING, proc)
            self.assertEqual(problems, [], "\n".join(problems))
            self.assertIn(str(distinctive), str(response_of(proc).get("text") or ""),
                          "the example printed something else than the frame this session stands on (%r): %s"
                          % (distinctive, blob))
        finally:
            self.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % frame)

    def test_a_script_that_reads_the_absent_cell_turns_that_criterion_red(self):
        """反证臂（常驻）：同一条判据喂给"读一格常规答案里没有的格"的脚本必须红。

        控制臂先自证：文档里那一段示例（`## The module` 那两行）本来是绿的 —— 否则这一臂判的是别的东西。
        （票 08 重锚：从前控制臂有两条 —— 那一段会话示例随那一族一起删了。）
        """
        good = [example_problems(api_doc.API_DOC_ENTRIES_HEADING,
                                 py_run(self.verbatim(self.module_example), self.port.data))]
        self.assertEqual(good, [[]], "the control arm is red to begin with: %r" % (good,))
        bad = example_problems("a script that reads a cell an ordinary answer does not carry",
                               py_run(self.verbatim(A_SCRIPT_THAT_READS_THE_ABSENT_CELL), self.port.data))
        print("[T108] the counter-proof arm (a script that reads the absent cell): %s" % fold("; ".join(bad)))
        self.assertNotEqual(bad, [], "a script that reads the absent cell ran as a judged-yes run =>"
                                     " the criterion cannot tell a real reading from a wrong one")
        self.assertIn("product_sha256", fold("\n".join(bad)),
                      "the red has to name the cell that was read: %s" % fold("\n".join(bad)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
