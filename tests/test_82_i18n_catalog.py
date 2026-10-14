#!/usr/bin/env python3
"""界面文案目录 + tr()：key 集合双向相等、界面文本字面量普查、回落链与「点一下换语言」。

**判据（1）key 集合双向相等**：目录的**每一个** key 都要有调用点问它，代码问的每一个 key 也都要在目录里。
多一个或少一个都红，红的话点名那个 key。取 key 的地方有五族，五族都不是手抄的：
  * 源码里的 tr("...") 字面量（先剥注释再扫 src/gui 下的 .cpp/.h）；
  * 动作族：key 从**稳定名**长出来（action.<name 去掉 mmdm_action_ 前缀>、action_tip.<同一个后缀>），
    名字从**窗口探针**的 [OK] window action <name> 那几行读；
  * 菜单族（menu.<objectName 去掉 mmdm_menu_ 前缀>）与属性面板的分量族（prop.component.<分量名>）：
    分别从菜单 objectName 与探针 [PROPS] 的 live=[...] 那一串读；
  * language.<code>：语言码那份短名单，目录里多出第三种语言码时双向核对会点名它。
  * **打包器那一族**（readme.*）：README 的散文与窗口的界面文本读的是**同一份目录**（票 02），所以
    README 的每一句也在这里两个方向对死。三小族：固定的散文 key 从 tools/ 下那两个文件的字符串
    字面量里扫（整条就是一个 key 的那些）；每一句人话从**稳定名**长出来（readme.walkthrough.note.<后缀>，
    后缀与 action. 那一族同一份来源）；控制端口那几条 notice 从**端口那份契约**长出来
    （readme.control_port.note.<id>，id 是 tests/test_92_control_port.py 的 NOTICE_IDS）。
    另外：readme.* 的每一条都要有**每一种语言**的那一列 —— 包里一种语言一份 README，缺一列那一份就会
    回落成英文，两份 README 又变成同一份。

**判据（2）字面量普查（best-effort）**：**src/gui 下每一个装着界面文本调用点的文件**都要扫，
而那一格上的字面量只许是走 tr() 的 key —— 豁免清单必须是**空的**：窗口文案一条都不许留在代码里
（真要留哪一句，先把抵着它的那条判据改成稳定读数，清单里再逐条写清理由）。
先剥注释；不做完整词法分析（不认原始字符串、字符字面量里的记号），所以藏在变量后面的字面量它看不见。
扫描的文件集本身也双向：有一个**装着调用点却没被扫**的文件就红，集合里有一个**不再有调用点**的文件也红。

**行为判据**：默认语言取系统区域；点名的语言决定读哪一列；目录里没有的那种语言回落英文；
目录没读到 / key 不在目录里 ⇒ 渲染 key 本身（永远不空、不崩），并且状态栏那一格看得出来；
状态栏那一格**点一下就换语言**，窗口标题 / 菜单 / 面板标题 / 动作文本立刻重画（同一次进程里）。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import ast
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tokenize
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_13_gui_shell import gui_environment  # noqa: E402
#   端口那份契约（那几条 notice 的 id）：README 那一节的 key 从它长出来。它留在 test_92 里是
#   因为那里是端口的判据（tests/test_93 的包验收读的也是这一份）—— 目录不许自己声明自己那几条。
from test_92_control_port import NOTICE_IDS  # noqa: E402
import portable_common as common  # noqa: E402 —— 同一份目录的读法与 README 那一族的 key 前缀

import tmp_root

GUI = os.path.join(ROOT, "src", "gui")
CATALOG_REL = os.path.join("i18n", "catalog.tsv")
CATALOG = os.path.join(ROOT, CATALOG_REL)
CATALOG_RULES = os.path.join("i18n", ".gitattributes")

#: 「把文字放上屏幕」的那几个调用点：菜单、动作、面板与窗口标题、按钮与树表头、状态提示、
#: 悬浮提示、进度条那一格。help 面板的 setPlainText 不在里面：它装的是 usage_text() 那个载荷
#: （接口文本，由别的判据逐字钉着），不是界面文案。
UI_TEXT_SITES = (
    "setWindowTitle", "addMenu", "new QMenu", "add_menu",
    "addAction", "new QAction",
    "addDockWidget", "new QDockWidget",
    "new QPushButton", "new QLabel", "setText", "setHeaderLabels",
    "setStatusTip", "setToolTip", "setFormat",
)

#: 判据（1）第五族扫的那两个文件：README 的散文 key 就写在那里（打包器与它的共享事实）。
README_SOURCES = (os.path.join("tools", "pack_portable.py"),
                  os.path.join("tools", "portable_common.py"))

#: 判据（2）扫的文件集，**双向**：装着调用点却不在这里 = 红；在这里却不再有调用点 = 红。
SCAN_FILES = (
    #   票 11：控制端口在状态栏那一格上写界面文案（tr()），另外那个注入的模态对话框也有窗口标题。
    os.path.join("src", "gui", "control_port.cpp"),
    #   票 01：问一句那条路在真窗口下开一个真的模态问题（setWindowTitle / setText 两个调用点；
    #   它装的是**被传进来的**那一份接口文本，所以下面那个"括号里没有中文字面量"扫法在这里是安静的）。
    os.path.join("src", "gui", "file_dialogs.cpp"),
    os.path.join("src", "gui", "console_panel.cpp"),
    #   进程入口那一族拆开之后，界面文案的两个调用点（自检窗口的标题与标签）住在这里。
    os.path.join("src", "gui", "entry_commands.cpp"),
    os.path.join("src", "gui", "outliner.cpp"),
    os.path.join("src", "gui", "properties_panel.cpp"),
    os.path.join("src", "gui", "shell.cpp"),
    os.path.join("src", "gui", "timeline_panel.cpp"),
)

#: 这几个文件里的界面文案是**先落成一个值**、后面才 setText 的（属性面板的状态行、大纲的行文字、
#: 时间轴的活标签）—— 对「调用点」那种扫法，那一句是隐形的（它压根不在 setText 的括号里）。
#: 所以这几个文件按**整文件**扫：剥掉注释之后，任何一个带中日韩字符的字符串字面量都红。
WHOLE_FILE_FILES = (
    os.path.join("src", "gui", "outliner.cpp"),
    os.path.join("src", "gui", "properties_panel.cpp"),
    os.path.join("src", "gui", "timeline_panel.cpp"),
)

#: 留在代码里的中文界面文本：**一条都不许有**。
#: 这套工具还没有用户、不付兼容成本：别人因为某条旧判据抵着一句中文就把界面文案留在代码里，
#: ——那只是把债存在判据里。所以判据反过来读的那些中文字面量（menus=File,Edit,View,Help、播放按钮、
#: 没有会话、不提供取消、label=）都改成了**稳定读数**（objectName / 布尔 / 键名 / 计数）或从目录里读。
#: 留下来的中文只有一类：帮助 / 诊断 / 报告 / 端口结论那些**接口文本**（它们本来就是英文契约，
#: 判据逐字钉着，也不进目录）。动作的显示文本与那句人话（label / what）都走目录了。
EXEMPT_UI_TEXT = ()
#: **代码**认得的语言码（i18n.cpp 的 language_code / supported_languages）：它与目录里实际出现的
#: lang 必须**双向相等** —— 代码认得而目录没有 ⇒ 那种语言回落成英文（打包器却会以为它存在）；
#: 目录有而代码不认得 ⇒ 那一列谁也读不到。这份短名单是判据侧对「代码认得哪些」的唯一声明。
CODE_LANGUAGES = ("en", "zh")

CJK = re.compile("[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")
KEY_CHARSET = re.compile(r"^[A-Za-z0-9_.-]+$")
ACTION_PREFIX = "mmdm_action_"
MENU_PREFIX = "mmdm_menu_"
MENU_NAMES = ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")

#: tr() 里这两个字面量是**拼接的前缀**，不是 key：完整的 key 从稳定名长出来（见 KeySetTest）。
PREFIX_KEYS = {"action.", "action_tip.", "menu.", "prop.component.",
               #   README 那两族的 key 也是拼出来的（后缀来自稳定名 / notice id），前缀本身不是 key。
               common.WALKTHROUGH_NOTE_PREFIX, common.CONTROL_PORT_NOTE_PREFIX}

FIXTURE_MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
FIXTURE_MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")

I18N_HEAD = re.compile(
    r'^\[I18N\] (?P<tag>.+): language=(?P<language>\S+) requested=(?P<requested>\S*) '
    r'locale=(?P<locale>\S+) fallback="(?P<fallback>[^"]*)" catalog=(?P<catalog>\S+) '
    r'entries=(?P<entries>\d+) skipped=(?P<skipped>\d+) notice="(?P<notice>[^"]*)"$')
I18N_TITLES = re.compile(
    r'^\[I18N\] (?P<tag>.+?) titles: window_title="(?P<window_title>[^"]*)" '
    r'menu_titles="(?P<menu_titles>[^"]*)" docks="(?P<docks>[^"]*)" '
    r'status_label="(?P<status_label>[^"]*)" action_labels="(?P<action_labels>[^"]*)" panels=(?P<panels>.+)$')
I18N_TIP = re.compile(r'^\[I18N\] (?P<tag>.+?) tip (?P<name>\S+)="(?P<text>[^"]*)"$')
PANEL_FIELD = re.compile(r'(?P<key>[a-z_]+)="(?P<value>[^"]*)"')
ACTION_LINE = re.compile(r"^\[OK\]\s+window action (?P<name>\S+) found=1 ")
PROPS_LIVE = re.compile(r"live=\[(?P<live>[^\]]*)\]")

#: 防空洞下界：扫到的调用点 / 剥掉的注释字符至少要有这么多，否则「扫了个空」也算绿。
MIN_SITES = 40
MIN_STRIPPED_COMMENTS = 200

TMP = tmp_root.tmp_dir("t82-i18n-catalog")

# ================================ 目录（纯文本那一层） ================================

def read_catalog(path=CATALOG):
    """解析目录 -> ({(key, lang): text}, 逐行行表, 原始字节)。"""
    with open(path, "rb") as handle:
        raw = handle.read()
    text = raw.decode("utf-8")
    rows = []
    for number, line in enumerate(text.split("\n"), start=1):
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        rows.append((number, fields[0] if len(fields) > 0 else "",
                     fields[1] if len(fields) > 1 else "",
                     fields[2] if len(fields) > 2 else "", len(fields)))
    return {(key, lang): value for _n, key, lang, value, _c in rows}, rows, raw


def catalog_keys(table):
    return {key for key, _lang in table}


def text_of(table, key, lang):
    return table.get((key, lang), "")


def keys_without_english(table):
    """目录里没有英文默认行的那些 key（回落链的第二段就靠它们）。"""
    return {key for key, _lang in table if (key, "en") not in table}


def catalog_line_ending_problems(raw):
    """行尾必须是纯 LF（那个目录自己的 .gitattributes 这么说）：混进一个 CR 就点名。"""
    problems = []
    if b"\r" in raw:
        problems.append("the checked-out bytes hold %d CR: the rule is eol=lf, a CR mixed in makes "
                        "the parsed row count change with core.autocrlf" % raw.count(b"\r"))
    if not raw.endswith(b"\n"):
        problems.append("the file does not end with a newline")
    if raw.endswith(b"\n\n"):
        problems.append("the file ends with one blank line too many")
    return problems


# ================================ 判据 1：key 集合 ================================

def strip_comments(text):
    """剥掉 // 与 /* */。会跟着字符串走（字符串里的 // 不是注释），但不做完整词法分析。"""
    out = []
    index = 0
    size = len(text)
    while index < size:
        char = text[index]
        if char in ('"', "'"):
            out.append(char)
            index += 1
            while index < size:
                if text[index] == "\\" and index + 1 < size:
                    out.append(text[index:index + 2])
                    index += 2
                    continue
                out.append(text[index])
                if text[index] == char or text[index] == "\n":
                    index += 1
                    break
                index += 1
            continue
        if char == "/" and index + 1 < size and text[index + 1] == "/":
            while index < size and text[index] != "\n":
                index += 1
            continue
        if char == "/" and index + 1 < size and text[index + 1] == "*":
            index += 2
            while index + 1 < size and not (text[index] == "*" and text[index + 1] == "/"):
                index += 1
            index += 2
            continue
        out.append(char)
        index += 1
    return "".join(out)


def read_text(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def comment_spans(path):
    body = read_text(path)
    return len(body) - len(strip_comments(body))


def source_tr_keys(root=GUI):
    """源码里 tr("...") 字面量取到的 key（剥注释之后扫，所以注释里的例子不算）。"""
    keys = set()
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in sorted(filenames):
            if not name.endswith((".cpp", ".h")):
                continue
            body = strip_comments(read_text(os.path.join(dirpath, name)))
            for match in re.finditer(r"(?<![\w])tr\(\s*\"([^\"]*)\"", body):
                keys.add(match.group(1))
    return keys


def key_suffix(name, prefix):
    return name[len(prefix):] if name.startswith(prefix) else name


def action_keys_from_names(names):
    suffixes = {key_suffix(name, ACTION_PREFIX) for name in names if name.startswith(ACTION_PREFIX)}
    return {"action." + s for s in suffixes} | {"action_tip." + s for s in suffixes}


def menu_keys_from_names(names=MENU_NAMES):
    return {"menu." + key_suffix(name, MENU_PREFIX) for name in names if name.startswith(MENU_PREFIX)}


def component_keys_from_names(names):
    return {"prop.component." + name for name in names}


def walkthrough_note_keys(names):
    """README「怎么用」那一节的每一句人话：key 从**稳定名**长出来（与 action. 那一族同一份来源）。"""
    return {common.WALKTHROUGH_NOTE_PREFIX + key_suffix(name, ACTION_PREFIX)
            for name in names if name.startswith(ACTION_PREFIX)}


def control_port_note_keys(ids):
    """README「控制端口」那一节的那几条：id 是**端口那份契约**（test_92 的 NOTICE_IDS），不是目录自己说了算。"""
    return {common.CONTROL_PORT_NOTE_PREFIX + name for name in ids}


def python_string_literals(path):
    """一个 .py 里那些**整条就是一个字符串**的字面量（tokenize 读，注释与 docstring 里的写作不算）。"""
    with open(path, "r", encoding="utf-8") as handle:
        source = handle.read()
    found = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.STRING:
            continue
        try:
            found.append(ast.literal_eval(token.string))
        except (ValueError, SyntaxError):      # f-string / 拼起来的写作：这里不判它
            continue
    return found


def packager_readme_keys(root=ROOT):
    """**打包器**那一族：README 的固定散文 key（tools/ 下那两个文件的字符串字面量里那些 readme.*）。

    只认**整条**就是一个 readme.* key 的字面量：docstring / 注释里提到一个 key 的写法不算（那正是
    best-effort 的边界，写在模块 docstring 里）。前缀那几个不算 key（它们与动作族一样是拼出来的）。
    """
    keys = set()
    for rel in README_SOURCES:
        for literal in python_string_literals(os.path.join(root, rel)):
            if isinstance(literal, str) and re.fullmatch(r"readme\.[A-Za-z0-9_.-]+", literal):
                keys.add(literal)
    return keys - PREFIX_KEYS


def key_set_verdict(asked, present):
    """-> (缺的那几个, 多的那两个)：两个方向都要空。"""
    return sorted(asked - present), sorted(present - asked)


def describe_key_set(asked, present):
    missing, extra = key_set_verdict(asked, present)
    if not missing and not extra:
        return "the key sets are equal in both directions (%d keys)" % len(asked)
    parts = []
    if missing:
        parts.append("keys the code asks for and the catalog does not have: %s" % ", ".join(missing))
    if extra:
        parts.append("keys the catalog has but no call site asks for: %s" % ", ".join(extra))
    return "; ".join(parts)


def describe(block):
    """探针读数的可读形式（判词要能一眼看出是语言、目录还是哪一句对不上）。"""
    head = block["head"]
    titles = block["titles"]
    return ("[I18N] %s language=%s requested=%s locale=%s fallback=%r catalog=%s entries=%s "
            "skipped=%s notice=%r window_title=%r menu_titles=%r docks=%r status_label=%r panels=%r"
            % (head["tag"], head["language"], head["requested"], head["locale"], head["fallback"],
               head["catalog"], head["entries"], head["skipped"], head["notice"],
               titles.get("window_title"), titles.get("menu_titles"), titles.get("docks"),
               titles.get("status_label"), block.get("panels", {})))


# ================================ 判据 2：字面量普查 ================================

def string_literals(text):
    """-> [(起点, 文本)]；只认普通字符串字面量（不做完整词法分析：原始字符串不在射程里）。"""
    found = []
    index = 0
    size = len(text)
    while index < size:
        char = text[index]
        if char in ('"', "'"):
            start = index
            index += 1
            pieces = []
            while index < size:
                if text[index] == "\\" and index + 1 < size:
                    pieces.append(text[index + 1])
                    index += 2
                    continue
                if text[index] == char or text[index] == "\n":
                    index += 1
                    break
                pieces.append(text[index])
                index += 1
            found.append((start, "".join(pieces)))
            continue
        if char == "/" and index + 1 < size and text[index + 1] in "/*":
            marker = text[index + 1]
            index += 2
            if marker == "/":
                while index < size and text[index] != "\n":
                    index += 1
            else:
                while index + 1 < size and not (text[index] == "*" and text[index + 1] == "/"):
                    index += 1
                index += 2
            continue
        index += 1
    return found


def site_regions(body, sites=UI_TEXT_SITES):
    """-> [(调用点名, 左括号位置, 右括号位置)]：调用点的参数区间。"""
    regions = []
    for site in sites:
        needle = site + "("
        index = body.find(needle)
        while index >= 0:
            open_at = index + len(site)
            depth = 0
            cursor = open_at
            while cursor < len(body):
                if body[cursor] == "(":
                    depth += 1
                elif body[cursor] == ")":
                    depth -= 1
                    if depth == 0:
                        break
                cursor += 1
            regions.append((site, open_at, cursor))
            index = body.find(needle, cursor if cursor > index else index + 1)
    return regions


def cjk_literal_offenders(path):
    """-> [(行号, 调用点名, 字面量)]：界面文本调用点上的字面量里的中日韩字符。

    行号是**剥掉注释之后**那个坐标系里的（剥注释会让偏移量平移，报原文行号是骗人的）。
    """
    body = strip_comments(read_text(path))
    offenders = []
    for site, open_at, close_at in site_regions(body):
        for start, literal in string_literals(body[open_at:close_at]):
            if CJK.search(literal):
                offenders.append((body.count("\n", 0, open_at + start) + 1, site, literal))
    return offenders


def whole_file_cjk_literals(path):
    """整文件扫（剥注释之后）：带中日韩字符的字符串字面量 [(行号, 字面量)]。

    给那几份「文案先落成值、后面才 set」的文件用：按调用点扫的话那一句在括号之外，判据看不见它。
    """
    body = strip_comments(read_text(path))
    offsets = [0]
    for line in read_text(path).splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    del offsets
    found = []
    raw = read_text(path)
    offsets = [0]
    for line in raw.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    for start, literal in string_literals(body):
        if CJK.search(literal):
            found.append((body.count("\n", 0, start) + 1, literal))
    return found


def gui_files_with_sites():
    """src/gui 下**装着界面文本调用点**的那些 .cpp（判据 2 的文件集自己也要双向）。"""
    names = []
    for entry in sorted(os.listdir(GUI)):
        if not entry.endswith(".cpp"):
            continue
        body = strip_comments(read_text(os.path.join(GUI, entry)))
        if site_regions(body):
            names.append(os.path.join("src", "gui", entry))
    return names


# ================================ 窗口探针（活控件那一侧） ================================

def run_probe(ops=("trigger:mmdm_action_new_project",), **env_overrides):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_UI_LANG", "MMDM_I18N_CATALOG", "MMDM_UI_LANG_CLICKS"):
        env.pop(name, None)
    env.update(env_overrides)
    argv = [environment.exe, "window_probe", "--profile", "none"]
    for op in ops:
        argv += ["--op", op]
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=900, env=env, cwd=ROOT)


def probe_blob(proc):
    return proc.stdout + proc.stderr


def i18n_blocks(proc):
    """-> {tag: {"head":…, "titles":…, "tips": {name: text}, "panels": {…}}}；tag 有三种：
    "window i18n"（起步）、"window i18n after-ops"（跑完 op 之后）、"window i18n after-clicks clicks=N"。"""
    blocks = {}
    current = None
    for line in proc.stdout.splitlines():
        head = I18N_HEAD.match(line.strip())
        titles = I18N_TITLES.match(line.strip())
        tip = I18N_TIP.match(line.strip())
        if head:
            current = head.group("tag")
            blocks.setdefault(current, {"head": {}, "titles": {}, "tips": {}})
            blocks[current]["head"] = head.groupdict()
        elif titles and current:
            fields = titles.groupdict()
            blocks[current]["titles"] = {k: fields[k] for k in
                                         ("window_title", "menu_titles", "docks", "status_label",
                                          "action_labels")}
            blocks[current]["panels"] = {m.group("key"): m.group("value")
                                         for m in PANEL_FIELD.finditer(fields["panels"])}
        elif tip and current:
            blocks[current]["tips"][tip.group("name")] = tip.group("text")
    if not blocks:
        raise AssertionError("the probe printed no [I18N] readings:\n%s\n%s"
                             % (proc.stdout[-4000:], proc.stderr[-2000:]))
    return blocks


def action_names_of(proc):
    return [match.group("name") for match in
            (ACTION_LINE.match(line.strip()) for line in proc.stdout.splitlines()) if match]


def component_names_of(proc):
    live = PROPS_LIVE.search(proc.stdout)
    if live is None:
        return []
    return [piece.split(":")[0] for piece in live.group("live").split(",") if piece.strip()]


def env_for(language, catalog_path=None, clicks=None):
    env = {"MMDM_UI_LANG": language}
    if catalog_path is not None:
        env["MMDM_I18N_CATALOG"] = catalog_path
    if clicks is not None:
        env["MMDM_UI_LANG_CLICKS"] = str(clicks)
    return env


def status_label_expected(table, code):
    return text_of(table, "status.language", code).replace(
        "%1", text_of(table, "language." + code, code))

class CatalogFileTest(unittest.TestCase):
    """目录本身：纯文本、行尾确定、每条 key 都带英文默认、值里没有会破坏行形状的字符。"""

    def setUp(self):
        self.table, self.rows, self.raw = read_catalog()

    def test_it_is_utf8_text_with_one_row_per_key_and_language(self):
        self.assertNotIn(b"\xef\xbb\xbf", self.raw, "the catalog must not carry a BOM (that would give the key on the first line three extra bytes)")
        self.assertEqual([], catalog_line_ending_problems(self.raw),
                         "the line endings are wrong (what is judged is the checked-out bytes: after parsing one compares the structure; to judge the bytes you need deterministic line endings first)")
        with tempfile.TemporaryDirectory() as tmp:
            crlf = os.path.join(tmp, "catalog.tsv")
            with open(crlf, "wb") as handle:
                handle.write(self.raw.replace(b"\n", b"\r\n"))
            with open(crlf, "rb") as handle:
                problems = catalog_line_ending_problems(handle.read())
            self.assertEqual(1, len(problems),
                             "counter-evidence: the line-ending check has to go red once the same content is written as CRLF: %s" % problems)
        problems = []
        for number, key, lang, value, count in self.rows:
            if count != 3:
                problems.append("line %d has %d fields (it has to have 3: key<TAB>lang<TAB>text)" % (number, count))
            if not KEY_CHARSET.match(key):
                problems.append("line %d: the key %r does not have the right shape (only A-Za-z0-9_.- is allowed)" % (number, key))
            if not lang or not lang.isascii() or not lang.islower():
                problems.append("line %d: the language code %r does not look like a language code (lowercase ASCII)" % (number, lang))
            if not value.strip():
                problems.append("the text on line %d is empty (empty text makes tr() fall back, and falling back is another thing)" % number)
            for char, why in (("\t", "TAB"), ("\n", "newline"), ('"', "double quote")):
                if char in value:
                    problems.append("the text on line %d holds a %s: the catalog is line by line and the probe readings are line by line"
                                    " (the double quote is the quote of that line)" % (number, why))
        self.assertEqual([], problems, "the catalog has bad lines:\n" + "\n".join(problems))
        order = [(key, lang) for _n, key, lang, _v, _c in self.rows]
        self.assertEqual(sorted(order), order,
                         "the lines of the catalog are not ordered by (key, language): the same content would lay itself out as two different byte sequences")
        self.assertEqual(len(order), len(set(order)), "the same (key, language) appears twice: tr() only takes the first one")
        self.assertEqual([], sorted(keys_without_english(self.table)),
                         "these keys have no English default line: the second leg of the fallback chain (this language is not translated -> English) is gone")

    def test_the_languages_are_exactly_the_ones_the_code_knows(self):
        """目录是**唯一**那份「有哪些语言」的声明（打包器按它枚举，一份语言一个 README 版本）：
        它与代码认得的语言必须**双向相等**，两个方向各错一条都红。"""
        in_catalog = {lang for _key, lang in self.table}
        without_rows = sorted(set(CODE_LANGUAGES) - in_catalog)
        unknown = sorted(in_catalog - set(CODE_LANGUAGES))
        self.assertEqual([], without_rows,
                         "a language the code knows but the catalog has no row for: under that language tr() only falls back to "
                         "English, while the packager would think it exists (it would ship a README that falls "
                         "back to English): %s" % without_rows)
        self.assertEqual([], unknown,
                         "a language the catalog has but the code does not know: nobody can read that column (yet the packager "
                          "would ship a README for it): %s"
                         % unknown)
        for code in CODE_LANGUAGES:
            self.assertTrue(any(key == "language." + code for key, _lang in self.table),
                            "the language.%s entry is not in the catalog: then the status bar cell cannot report which language it is using" % code)


    def test_every_readme_sentence_has_a_row_for_every_language(self):
        """README 那一族（readme.*）**每一种语言都要有那一列**。

        包里的 README 是一种语言一份（读者按自己的区域挑）：缺一列 ⇒ 那一份会回落成英文，两份 README
        又变成同一份 —— 那正是这一族的 key 进目录要消灭的那件事。窗口那一族不判这一条（tr() 的回落链
        对窗口是有用的）；README 这一族不许回落。
        """
        keys = sorted(key for key in catalog_keys(self.table) if key.startswith(common.README_KEY_PREFIX))
        self.assertGreaterEqual(len(keys), 30,
                                "only %d readme.* keys were read: this criterion would judge an empty thing" % len(keys))
        missing = [(key, code) for key in keys for code in CODE_LANGUAGES
                   if (key, code) not in self.table]
        self.assertEqual([], missing,
                         "these README sentences have no row in that language (that copy of the README would fall back "

                         "to English, while one README per language is the whole point): %s" % missing)
    def test_dropping_one_key_names_it_and_a_dropped_english_row_names_it(self):
        """反证：目录少一整条 key（两行）时「缺英文默认」那一族不该误伤别的 key；
        而只删掉一整条 key 的 en 行时，点名的必须正是它。"""
        for victim in sorted(catalog_keys(self.table)):
            trimmed = {(key, lang): value for (key, lang), value in self.table.items()
                       if key != victim}
            self.assertEqual([], sorted(keys_without_english(trimmed)),
                             "after deleting the two rows of %s, every remaining entry still carries its English default row: %s"
                             % (victim, sorted(keys_without_english(trimmed))))
        zh_only = {(key, lang): value for (key, lang), value in self.table.items()
                   if not (key == "dock.help" and lang == "en")}
        self.assertEqual(["dock.help"], sorted(keys_without_english(zh_only)),
                         "when only the English default row of dock.help is deleted, the one named must be exactly it: %s"
                         % sorted(keys_without_english(zh_only)))

    def test_the_catalog_path_carries_its_own_line_ending_rule(self):
        self.assertTrue(os.path.isfile(os.path.join(ROOT, CATALOG_RULES)),
                        "the catalog has no .gitattributes of its own next to it (ADR-0016: the rule lives next to that tree, no root-wide wildcard)")

        def attrs(rel):
            proc = subprocess.run(["git", "check-attr", "text", "eol", "--", rel],
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", cwd=ROOT)
            got = {}
            for line in proc.stdout.splitlines():
                _path, name, value = line.split(":")
                got[name.strip()] = value.strip()
            return got

        here = attrs(CATALOG_REL)
        self.assertEqual("set", here.get("text"),
                         "the text attribute of the catalog is not set: it has no deterministic-line-endings guarantee: %s" % here)
        self.assertEqual("lf", here.get("eol"), "the line-ending rule of the catalog is not eol=lf: %s" % here)
        # 对照臂（两个，都不赊过当前哪一棵树的规则写法）：
        #  ① 仓库根不能有 .gitattributes：一条根通配会让**每个**路径都报 set，
        #    这条 git 检查就没法区分「规则落在目录自己身边」与「没规则」（ADR-0016：不做仓库根通配）。
        #  ② 在一个临时小树里真做一次：一棵子树 eol=lf、兄弟树什么都没有 →
        #    同一条命令必须能分开两者（探针自己没错，不靠“哪一棵树还没规则”）。
        self.assertFalse(os.path.isfile(os.path.join(ROOT, ".gitattributes")),
                         "there is an extra .gitattributes at the repository root: it would move the checked-out bytes of hundreds of files at once and make 'there is a rule' meaningless (ADR-0016)")
        probe = tempfile.mkdtemp(prefix="t82-attr-control-")
        try:
            with open(os.path.join(probe, ".gitattributes"), "w", encoding="utf-8") as handle:
                handle.write("catalog/* text eol=lf" + chr(10))
            os.makedirs(os.path.join(probe, "catalog"))
            subprocess.run(["git", "init", "-q"], cwd=probe, check=True)
            inside = subprocess.run(["git", "check-attr", "text", "eol", "--", "catalog/x.tsv"],
                                    cwd=probe, capture_output=True, text=True, encoding="utf-8",
                                    errors="replace").stdout
            sibling = subprocess.run(["git", "check-attr", "text", "eol", "--", "elsewhere/x.tsv"],
                                     cwd=probe, capture_output=True, text=True, encoding="utf-8",
                                     errors="replace").stdout
        finally:
            shutil.rmtree(probe, ignore_errors=True)
        self.assertIn("set", inside, "the side of the control tree that does have the rule has to report set: %s" % inside)
        self.assertIn("lf", inside, inside)
        self.assertIn("unspecified", sibling,
                      "the side of the control tree that has no rule has to report unspecified: %s" % sibling)


class KeySetTest(unittest.TestCase):
    """判据（1）：代码里用到的 key 集合 == 目录里的 key 集合（双向）。"""

    @classmethod
    def setUpClass(cls):
        gui_environment()
        cls.proc = run_probe()
        cls.table, _rows, _raw = read_catalog()
        cls.action_names = action_names_of(cls.proc)
        cls.component_names = component_names_of(cls.proc)

    def asked_keys(self):
        """代码 / 打包器问目录要的那些 key：字面量那一族 + 四个按稳定名拼出来的族 + README 那一族。"""
        return ((source_tr_keys() - PREFIX_KEYS)
                | action_keys_from_names(self.action_names)
                | menu_keys_from_names()
                | component_keys_from_names(self.component_names)
                | {"language." + code for code in CODE_LANGUAGES}
                | packager_readme_keys()
                | walkthrough_note_keys(self.action_names)
                | control_port_note_keys(NOTICE_IDS))
    def test_every_asked_key_is_in_the_catalog_and_no_catalog_key_is_unused(self):
        asked = self.asked_keys()
        present = catalog_keys(self.table)
        missing, extra = key_set_verdict(asked, present)
        self.assertEqual([], missing,
                         "keys the code asks for and the catalog does not have (tr() renders the key itself for them): %s" % missing)
        self.assertEqual([], extra,
                         "keys in the catalog that no call site asks for (unused entries: delete them or use them): %s" % extra)
        self.assertEqual(describe_key_set(asked, present),
                         "the key sets are equal in both directions (%d keys)" % len(asked), "only when both directions are empty does it pass")
        self.assertGreaterEqual(len(asked), 70,
                                "too few keys were picked up (%d): the scan or the action/component list came back empty, this criterion would spin idle"
                                % len(asked))
        #   20 = 16 + 票 02 的两条预览格子动作 + 票 05 的重置物理（菜单项始终在，只在实时预览下做事）
        #   + 票 06 把"导入"拆成两项（导入 PMX 模型 / 导入 VMD 动作 —— 菜单上真的多一项）。
        self.assertEqual(len(self.action_names), 20,
                         "the number of actions the probe reports changed (%d): the keys of the action and action_tip families grow out of them"
                         % len(self.action_names))
        self.assertEqual(sorted(self.component_names),
                         sorted(["px", "py", "pz", "rx", "ry", "rz", "rw"]),
                         "the component names the probe reports have changed: the keys of the property-panel family grow out of them")

    def test_deleting_one_key_from_the_catalog_names_that_key(self):
        """反证：目录少一个 key 时，同一个判定必须红并点名那一个。"""
        asked = self.asked_keys()
        present = catalog_keys(self.table)
        for victim in sorted(present):
            trimmed = {key for key in present if key != victim}
            missing, extra = key_set_verdict(asked, trimmed)
            self.assertEqual([victim], missing,
                             "after deleting %s from the catalog, this verdict did not name it (missing=%s extra=%s)"
                             % (victim, missing, extra))
            self.assertEqual([], extra, "deleting only %s must not produce an 'nobody asks' direction" % victim)

    def test_a_missing_language_row_is_a_separate_verdict(self):
        """少一整行语言（key 还在）时，key 集合那条判据**不会**红 —— 这是它的边界，不是它的漏洞。"""
        asked = self.asked_keys()
        without_en_row = {(key, lang) for key, lang in self.table
                          if not (key == "dock.help" and lang == "en")}
        missing, extra = key_set_verdict(asked, {key for key, _lang in without_en_row})
        self.assertEqual([], missing, "when one language row is missing the key is still in the set (this criterion does not own that half): %s" % missing)
        self.assertEqual([], extra, extra)
        self.assertEqual(["dock.help"], sorted(keys_without_english(without_en_row)),
                         "the entry that lost its en row has to be named here: %s"
                         % sorted(keys_without_english(without_en_row)))


class LiteralScanTest(unittest.TestCase):
    """判据（2）：界面文本调用点上的字面量普查（best-effort：先剥注释，不做词法分析）。"""

    def test_the_scanned_file_set_is_exactly_the_files_that_hold_ui_text_sites(self):
        found = gui_files_with_sites()
        missing = sorted(set(found) - set(SCAN_FILES))
        stale = sorted(set(SCAN_FILES) - set(found))
        self.assertEqual([], missing,
                         "these files hold interface-text call sites but were not scanned (the file set of criterion 2 has to follow the code): %s"
                         % missing)
        self.assertEqual([], stale,
                         "the files in the set no longer have interface-text call sites (either delete them or this criterion is already spinning idle): %s"
                         % stale)

    def test_no_ui_text_site_carries_an_unexempted_cjk_literal(self):
        found = []
        for rel in SCAN_FILES:
            path = os.path.join(ROOT, rel)
            if rel in WHOLE_FILE_FILES:
                found += [(rel, "(whole file)", literal)
                          for _line, literal in whole_file_cjk_literals(path)]
                continue
            for _line, site, literal in cjk_literal_offenders(path):
                found.append((rel, site, literal))
        declared = {(rel, site, literal) for rel, site, literal, _why in EXEMPT_UI_TEXT}
        unexempted = sorted(set(found) - declared)
        self.assertEqual([], unexempted,
                         "the CJK literals at those call sites neither go through tr() nor are on the exemption list (an inline literal is completely invisible to the key-set criterion):\n"
                         + "\n".join("%s [%s] %r" % row for row in unexempted))
        stale = sorted(declared - set(found))
        self.assertEqual([], stale,
                         "some entries of the exemption list no longer hold (the sentence was routed away or deleted):\n"
                         + "\n".join("%s [%s] %r" % row for row in stale))

    def test_the_exempt_list_is_empty(self):
        """豁免清单必须是空的：多一条就红（窗口文案不许留在代码里），而清单本身是**双向**的 ——
        少一条由上面那条判据抓（代码里真有那句没人豁免）。"""
        self.assertEqual((), EXEMPT_UI_TEXT,
                         "the exemption list is not empty: interface copy must not stay in the code. If a sentence really has to stay, first turn the criterion that pins it into a stable reading (objectName / boolean / key name / count) or into a read from the catalog, and write the reason down here.")
        for rel, site, literal, why in EXEMPT_UI_TEXT:
            self.assertTrue(str(why).strip(), "%s [%s] %r: the exemption has no reason written down" % (rel, site, literal))

    def test_the_scan_is_not_scanning_nothing(self):
        """反证 / 防空洞：扫描器必须真的扫到了调用点、真的剥掉了注释、真的看得见字面量。"""
        sites = 0
        stripped = 0
        for rel in SCAN_FILES:
            body = strip_comments(read_text(os.path.join(ROOT, rel)))
            sites += len(site_regions(body))
            spans = comment_spans(os.path.join(ROOT, rel))
            self.assertGreater(spans, 0, "%s has not a single comment: the comment-stripping step is spinning idle" % rel)
            stripped += spans
        self.assertGreaterEqual(sites, MIN_SITES,
                                "only %d call sites were scanned (lower bound %d): the call-site list no longer matches these files"
                                % (sites, MIN_SITES))
        self.assertGreaterEqual(stripped, MIN_STRIPPED_COMMENTS,
                                "only %d characters of comments were stripped out of these files (lower bound %d): comment stripping did almost nothing"
                                % (stripped, MIN_STRIPPED_COMMENTS))
        with tempfile.TemporaryDirectory() as tmp:
            sample = os.path.join(tmp, "panel.cpp")
            with open(sample, "w", encoding="utf-8", newline="\n") as handle:
                handle.write('// 注释里的中文不算：新建工程\n'
                             'void f() { data_label->setText(i18n::tr("timeline.hint"));\n'
                             '          label->setText(QString::fromUtf8("面板：还没有会话"));\n'
                             '          progress->setFormat(QString::fromUtf8("导出 %v 帧")); }\n')
            hits = cjk_literal_offenders(sample)
            self.assertEqual(2, len(hits), "the injected CJK literals were not picked up: %r" % hits)
            self.assertEqual([("setText", "面板：还没有会话"), ("setFormat", "导出 %v 帧")],
                             [(site, literal) for _line, site, literal in hits])
            self.assertEqual([3, 4], [line for line, _site, _literal in hits],
                             "when it goes red it has to name the line numbers: %r" % (hits,))

class LanguageSelectionTest(unittest.TestCase):
    """回落链与「点一下换语言」的行为判据：读的都是**活控件**的文本。"""

    @classmethod
    def setUpClass(cls):
        gui_environment()
        cls.table, _rows, _raw = read_catalog()

    def probe(self, **env_overrides):
        proc = run_probe(**env_overrides)
        self.assertEqual(proc.returncode, 0,
                         "the probe has to be green (rc=0): switching the language must not change any other conclusion\n%s" % probe_blob(proc))
        self.assertNotIn("[FAIL]", proc.stdout, "the probe judged itself red:\n%s" % proc.stdout)
        return proc, i18n_blocks(proc)

    def loaded(self, **env_overrides):
        proc, blocks = self.probe(**env_overrides)
        head = blocks["window i18n"]["head"]
        self.assertEqual("loaded", head["catalog"], "under this injection the catalog has to be readable: %s" % describe(blocks["window i18n"]))
        self.assertEqual("0", head["skipped"], "the catalog has bad lines: %s" % describe(blocks["window i18n"]))
        self.assertEqual("", head["notice"], "it read the catalog and still names that it did not: %s" % describe(blocks["window i18n"]))
        return proc, blocks["window i18n"]

    def test_the_default_language_is_the_one_the_system_locale_asks_for(self):
        _proc, block = self.loaded()
        head = block["head"]
        locale = head["locale"]
        wanted = "zh" if locale.lower().startswith("zh") else "en"
        self.assertEqual(wanted, head["language"],
                         "the default language did not follow the system locale: locale=%s expected language=%s, got %s"
                         % (locale, wanted, head["language"]))
        self.assertEqual(locale, head["requested"],
                         "when no language is asked for, the 'by system locale' cell has to report the system locale itself: %s" % describe(block))
        base = locale.split("_")[0].split("-")[0]
        if base in CODE_LANGUAGES:
            self.assertEqual("", head["fallback"],
                             "the system locale is recognizable anyway, it must not name a fallback reason: %s" % describe(block))
        else:
            self.assertIn(locale, head["fallback"],
                          "when the system locale is not recognizable, falling back to English has to say which locale is not: %s" % describe(block))

    def assert_renders_column(self, case, block, code, action_names):
        titles = block["titles"]
        case.assertEqual(code, block["head"]["language"], "the language did not switch over: %s" % describe(block))
        case.assertEqual(text_of(case.table, "window.title", code), titles["window_title"],
                         "the window title is not the %s column of the catalog: %s" % (code, describe(block)))
        case.assertEqual([text_of(case.table, "menu." + name, code) for name in
                          ("file", "edit", "view", "help")],
                         titles["menu_titles"].split(","),
                         "the menu titles are not the %s column of the catalog: %s" % (code, describe(block)))
        case.assertEqual([text_of(case.table, "dock." + name, code) for name in
                          ("outliner", "properties", "help")],
                         titles["docks"].split("|"),
                         "the dock titles are not the %s column of the catalog: %s" % (code, describe(block)))
        case.assertEqual(status_label_expected(case.table, code), titles["status_label"],
                         "the status bar cell does not say which language it is: %s" % describe(block))
        for name, shown in zip(action_names, titles["action_labels"].split("|")):
            wanted = text_of(case.table, "action." + key_suffix(name, ACTION_PREFIX), code)
            case.assertEqual(wanted, shown,
                             "the text of action %s is not the %s column of the catalog: %r != %r"
                             % (name, code, shown, wanted))
        for name, shown in block["tips"].items():
            wanted = text_of(case.table, "action_tip." + key_suffix(name, ACTION_PREFIX), code)
            case.assertEqual(wanted, shown,
                             "the status tip of action %s is not the %s column of the catalog: %r != %r"
                             % (name, code, shown, wanted))

    def test_each_requested_language_renders_that_column(self):
        for code in ("zh", "en"):
            proc, block = self.loaded(**env_for(code))
            self.assert_renders_column(self, block, code, action_names_of(proc))

    def test_the_rendered_panels_are_the_catalog_rows(self):
        """时间轴 / 属性面板 / 大纲面板自己印在控件上的那几句也要等于目录里那一列。"""
        for code in ("zh", "en"):
            proc, block = self.loaded(**env_for(code))
            panels = block["panels"]
            self.assertEqual(text_of(self.table, "timeline.no_session", code), panels["timeline_data"],
                             "the timeline cell is not the %s column of the catalog: %r" % (code, panels["timeline_data"]))
            self.assertEqual(text_of(self.table, "prop.no_session", code), panels["properties_state"],
                             "the properties-panel cell is not the %s column of the catalog: %r" % (code, panels["properties_state"]))
            tip_row = text_of(self.table, "timeline.play_tooltip", code)
            interval = "".join(char for char in panels["timeline_play_tip"] if char.isdigit())
            self.assertEqual(tip_row.replace("%1", interval), panels["timeline_play_tip"],
                             "the tooltip of the play button is not the %s column of the catalog: %r"
                             % (code, panels["timeline_play_tip"]))
            self.assertEqual(text_of(self.table, "export.progress.tooltip", code),
                             panels["progress_tip"],
                             "the tooltip of the progress cell is not the %s column of the catalog: %r"
                             % (code, panels["progress_tip"]))
            # 播放按钮与「没有会话」那两格也走目录（它们不再是豁免：判据改判稳定读数了）。
            self.assertEqual(text_of(self.table, "timeline.play", code), panels["timeline_play"],
                             "the text of the play button is not the %s column of the catalog: %r" % (code, panels["timeline_play"]))
            self.assertEqual(text_of(self.table, "timeline.no_session_short", code),
                             panels["timeline_frame"],
                             "the timeline frame-number cell is not the %s column of the catalog: %r"
                             % (code, panels["timeline_frame"]))
            self.assertIn("no session yet", panels["properties_pose"],
                          "the pose line carries the session's own diagnosis (pose.problem), not interface copy: %r"
                          % panels["properties_pose"])

    def test_the_rendered_panels_follow_the_session_with_a_model_loaded(self):
        """有会话时那几句（帧号 / 时刻 / 数据行 / 大纲行）也必须等于目录里那一列。"""
        for code in ("zh", "en"):
            proc = run_probe(ops=("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION),
                             **env_for(code))
            self.assertEqual(proc.returncode, 0, "the probe has to be green:\n%s" % probe_blob(proc))
            block = i18n_blocks(proc)["window i18n after-ops"]
            panels = block["panels"]
            wanted_frame = text_of(self.table, "timeline.frame", code)
            self.assertIn("帧" if code == "zh" else "Frame", wanted_frame,
                          "the shape of timeline.frame in the catalog changed: %r" % wanted_frame)
            self.assertTrue(panels["timeline_frame"].startswith(
                wanted_frame.split("%")[0].strip()),
                "with a session loaded, the frame-number cell is not the %s column of the catalog: %r" % (code, panels["timeline_frame"]))
            self.assertTrue(panels["timeline_data"].startswith(
                text_of(self.table, "timeline.data", code).split("%")[0].strip()),
                "with a session loaded, the data line is not the %s column of the catalog: %r" % (code, panels["timeline_data"]))
            self.assertEqual(text_of(self.table, "outliner.row.model", code), panels["outliner_kind"],
                             "the kind of the first outliner row is not the %s column of the catalog: %r" % (code, panels["outliner_kind"]))
            self.assertTrue(panels["properties_state"].startswith(
                text_of(self.table, "prop.state.model", code).split("%")[0].strip()),
                "the status line of the properties panel is not the %s column of the catalog: %r" % (code, panels["properties_state"]))

    def test_the_language_in_use_is_visible_in_the_window(self):
        for code, name in (("zh", text_of(self.table, "language.zh", "zh")),
                           ("en", text_of(self.table, "language.en", "en"))):
            _proc, block = self.loaded(**env_for(code))
            self.assertIn(name, block["titles"]["status_label"],
                          "the status bar cell (the text of the live widget) does not show which language is in use: %s" % describe(block))
            self.assertTrue(block["titles"]["status_label"].strip(),
                            "the language indication must not render blank: %r" % block["titles"]["status_label"])

    def test_the_menu_titles_are_chinese_under_the_chinese_locale(self):
        """菜单栏的四个标题现在是真正的中文；那 12 条判据改判 objectName（它们不判措辞）。"""
        _proc, block = self.loaded(**env_for("zh"))
        self.assertEqual(",".join(text_of(self.table, "menu." + name, "zh")
                                  for name in ("file", "edit", "view", "help")),
                         block["titles"]["menu_titles"],
                         "under the Chinese locale the menu titles are not the zh column of the catalog: %s" % describe(block))
        _proc2, english = self.loaded(**env_for("en"))
        self.assertEqual("File,Edit,View,Help", english["titles"]["menu_titles"],
                         "under the English locale the menu titles are not the en column of the catalog: %s" % describe(english))

    def test_a_language_without_a_translation_falls_back_to_english(self):
        proc, block = self.loaded(**env_for("fr"))
        self.assertEqual("en", block["head"]["language"],
                         "when the catalog has no fr column it has to fall back to English: %s" % describe(block))
        self.assertIn("fr", block["head"]["fallback"],
                      "falling back to English has to say why: %s" % describe(block))
        self.assert_renders_column(self, block, "en", action_names_of(proc))

    def test_a_missing_catalog_is_visible_and_still_renders(self):
        missing = os.path.join(TMP, "no-such-catalog.tsv")
        proc = run_probe(**env_for("zh", missing))
        block = i18n_blocks(proc)["window i18n"]
        head, titles, panels = block["head"], block["titles"], block["panels"]
        self.assertEqual(proc.returncode, 0,
                         "without a language catalog the window must not crash (the rc still has to be 0):\n%s" % probe_blob(proc))
        self.assertEqual("missing", head["catalog"], "it cannot read the catalog and still reports loaded: %s" % describe(block))
        self.assertEqual("0", head["entries"], "it did not read the catalog and still has entries: %s" % describe(block))
        self.assertIn("catalog", head["notice"], "the missing catalog has to be visible: %s" % describe(block))
        self.assertIn("no-such-catalog.tsv", head["notice"],
                      "the sentence about the missing catalog has to name which path it tried: %s" % describe(block))
        self.assertIn(head["notice"], titles["status_label"],
                      "the status bar cell has to show it too (the live widget reading): %s" % describe(block))
        self.assertEqual("window.title", titles["window_title"],
                         "when the catalog cannot be read, the window title has to render the key itself (not blank): %s" % describe(block))
        self.assertEqual("menu.file,menu.edit,menu.view,menu.help", titles["menu_titles"],
                         "when the catalog cannot be read, the menu titles have to render the keys themselves: %s" % describe(block))
        for field in ("window_title", "menu_titles", "docks", "status_label", "action_labels"):
            self.assertTrue(titles[field].strip(), "%s rendered blank" % field)
        for name, shown in block["tips"].items():
            self.assertEqual("action_tip." + key_suffix(name, ACTION_PREFIX), shown,
                             "when the catalog cannot be read, the status tip has to render the key itself: %r" % shown)
        self.assertEqual("timeline.no_session", panels["timeline_data"],
                         "when the catalog cannot be read, the timeline cell has to render the key itself: %r" % panels["timeline_data"])

    def test_a_key_missing_from_the_catalog_renders_the_key_itself(self):
        os.makedirs(TMP, exist_ok=True)
        victim = "dock.help"
        trimmed = os.path.join(TMP, "catalog-without-%s.tsv" % victim)
        with open(CATALOG, "r", encoding="utf-8") as handle:
            everything = handle.readlines()
        kept = [line for line in everything if not line.startswith(victim + "\t")]
        self.assertEqual(len(everything) - 2, len(kept),
                         "self-check failed: %s has to be exactly two rows in the catalog (zh / en), %d rows were deleted"
                         % (victim, len(everything) - len(kept)))
        with open(trimmed, "w", encoding="utf-8", newline="\n") as handle:
            handle.writelines(kept)
        _proc, block = self.loaded(**env_for("en", trimmed))
        docks = block["titles"]["docks"].split("|")
        self.assertEqual(victim, docks[2],
                         "after deleting %s from the catalog, the dock title has to render the key itself instead of blank: %s" % (victim, docks))
        self.assertEqual([text_of(self.table, "dock." + name, "en") for name in ("outliner", "properties")],
                         docks[:2], "deleting one key must not move the other two docks: %s" % docks)
        self.assertEqual(str(len(self.table) - 2), block["head"]["entries"],
                         "after deleting the two rows of %s the entry count of the catalog has to drop by 2: %s" % (victim, describe(block)))

    def test_clicking_the_language_cell_repaints_with_no_restart(self):
        """状态栏那一格点一下就换语言：同一进程里，窗口标题 / 菜单 / 面板标题 / 动作文本全变。"""
        proc, blocks = self.probe(**env_for("zh", clicks=1))
        self.assertIn("window i18n after-clicks clicks=1", blocks,
                      "after the click the probe has to print a second block of readings (after-clicks): %s" % sorted(blocks))
        before = blocks["window i18n"]
        after = blocks["window i18n after-clicks clicks=1"]
        self.assertEqual("zh", before["head"]["language"], "before the click it has to be Chinese: %s" % describe(before))
        self.assertEqual("en", after["head"]["language"],
                         "after one click it has to be English (the same process, no restart allowed): %s" % describe(after))
        # window_title 是品牌名，两列相同，它不会变；菜单标题现在会变（zh ⇄ en）。
        for field in ("menu_titles", "docks", "status_label", "action_labels"):
            self.assertNotEqual(before["titles"][field], after["titles"][field],
                                "%s did not change after one click: switching the language has to be visible at once" % field)
        self.assertEqual(status_label_expected(self.table, "en"), after["titles"]["status_label"],
                         "the status bar cell did not repaint after the click: %s" % describe(after))
        self.assert_renders_column(self, after, "en", list(before["tips"]))
        self.assertEqual(text_of(self.table, "export.progress.tooltip", "en"),
                         after["panels"]["progress_tip"],
                         "the progress-bar tooltip did not repaint after the click: %r" % after["panels"]["progress_tip"])
        self.assertNotEqual(before["panels"]["timeline_data"], after["panels"]["timeline_data"],
                            "the timeline cell did not repaint after the click: %r" % after["panels"]["timeline_data"])
        proc2, blocks2 = self.probe(**env_for("zh", clicks=2))
        back = blocks2["window i18n after-clicks clicks=2"]
        self.assertEqual("zh", back["head"]["language"],
                         "after two clicks it has to be back to Chinese: %s" % describe(back))
        self.assertEqual(proc.returncode, proc2.returncode,
                         "clicking a language must not change the conclusion of the probe (the two rc must be the same)")

    def test_the_language_cell_is_a_button_and_the_click_is_a_real_click(self):
        """反证：那一格必须真的是个按钮（不是标签），且点击走的是 set_language 那条公共路。"""
        _proc, block = self.loaded(**env_for("zh"))
        self.assertIn("语言：", block["titles"]["status_label"],
                      "the status bar cell does not say which language is in use now: %s" % describe(block))
        _proc2, blocks = self.probe(**env_for("zh", clicks=1))
        self.assertIn("Language:", blocks["window i18n after-clicks clicks=1"]["titles"]["status_label"],
                      "after one click that cell did not switch to the wording of the other language: %s"
                      % describe(blocks["window i18n after-clicks clicks=1"]))


class CatalogReachabilityTest(unittest.TestCase):
    """目录在运行期就在 exe 旁边，而且就是入库那一份。"""

    def test_the_catalog_next_to_the_exe_is_the_tracked_one(self):
        environment = gui_environment()
        deployed = os.path.join(os.path.dirname(environment.exe), "i18n", "catalog.tsv")
        self.assertTrue(os.path.isfile(deployed),
                        "there is no i18n/catalog.tsv next to the exe: tr() looks for it by applicationDirPath() at run time, so the build has to deploy the catalog there (src/gui/CMakeLists.txt)")
        with open(deployed, "rb") as handle:
            got = handle.read()
        with open(CATALOG, "rb") as handle:
            want = handle.read()
        self.assertEqual(want, got,
                         "the deployed copy and the committed copy are not the same bytes: a copy change will show no effect (or the old effect)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
