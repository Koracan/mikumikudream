#!/usr/bin/env python3
"""界面文案目录 + tr()：两条集合判据，外加回落链的行为判据。

**判据（1）key 集合双向相等**：代码里 tr() 取到的 key 集合 == 目录里的 key 集合。
多一个或少一个都红，红的话点名那个 key。取 key 的地方有两半，两半都不是手抄的：
  * 源码里的 tr("...") 字面量（先剥注释再扫 src/gui 下的 .cpp/.h）；
  * 菜单与动作那一族：它们的 key 从**稳定名**长出来（action.<name 去掉 mmdm_action_ 前缀），
    名字从**窗口探针**的 [OK] window action <name> 那几行读。

**判据（2）字面量扫描（best-effort）**：装着窗口界面文本的那两个文件里，**把文字放上屏幕的那几个
调用点**上不许有中日韩字面量。先剥注释；不做完整词法分析（不认原始字符串、字符字面量里的记号），
所以藏在变量后面的字面量它看不见 —— (1) 对内联字面量同样隐形，两条因此互补而不是重叠。
这两个文件里**仍然留着**的中文字面量是判据逐字钉着的报告/诊断文本与进度条那一格
（它们是接口文本，不是界面文案），它们不在下面这份调用点清单里。

**行为判据**：默认语言取系统区域；点名的语言决定目录里读哪一列；目录里没有的那种语言回落英文；
目录没读到 / key 不在目录里 ⇒ 渲染 key 本身（永远不空、不崩），并且状态栏那一格看得出来。
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment  # noqa: E402

GUI = os.path.join(ROOT, "src", "gui")
CATALOG_REL = os.path.join("i18n", "catalog.tsv")
CATALOG = os.path.join(ROOT, CATALOG_REL)
CATALOG_RULES = os.path.join("i18n", ".gitattributes")

#: 装着窗口界面文本的两个文件（判据 2 的射程）。
UI_TEXT_FILES = (os.path.join("src", "gui", "shell.cpp"), os.path.join("src", "gui", "main.cpp"))

#: 「把文字放上屏幕」的那几个调用点：菜单、动作、面板与窗口标题、按钮、树表头、状态栏标签。
UI_TEXT_SITES = (
    "setWindowTitle", "addMenu", "new QMenu", "add_menu",
    "addAction", "new QAction",
    "addDockWidget", "new QDockWidget",
    "new QPushButton", "new QLabel", "setText", "setHeaderLabels", "setStatusTip",
)

CJK = re.compile("[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")
KEY_CHARSET = re.compile(r"^[A-Za-z0-9_.-]+$")
ACTION_PREFIX = "mmdm_action_"
MENU_PREFIX = "mmdm_menu_"

#: tr() 里这两个字面量是**拼接的前缀**，不是 key：完整的 key 从稳定名长出来（见 KeySetTest）。
#: 少算它们，否则会把 "action." / "menu." 当成代码要的两个 key。
PREFIX_KEYS = {"action.", "menu."}

#: 目录里的语言码。language.<code> 那一族同样是拼出来的（i18n.cpp 的 language_name），
#: 所以它在「代码要的 key」里要按这一份清单列出来 —— 目录里多出第三种语言码时，双向核对会点名它。
CATALOG_LANGUAGES = ("en", "zh")

I18N_LINE = re.compile(
    r"^\[I18N\] window i18n: language=(?P<language>\S+) requested=(?P<requested>\S*) "
    r"locale=(?P<locale>\S+) fallback='(?P<fallback>[^']*)' catalog=(?P<catalog>\S+) "
    r"entries=(?P<entries>\d+) skipped=(?P<skipped>\d+) notice='(?P<notice>[^']*)' "
    r"window_title='(?P<window_title>[^']*)' menu_titles='(?P<menu_titles>[^']*)' "
    r"docks='(?P<docks>[^']*)' status_label='(?P<status_label>[^']*)' "
    r"action_labels='(?P<action_labels>[^']*)'$")
ACTION_LINE = re.compile(r"^\[OK\]\s+window action (?P<name>\S+) found=1 ")

#: 防空洞下界：扫到的调用点 / 文件 / 剥掉的注释段至少要有这么多，否则「扫了个空」也算绿。
MIN_SITES = 12
MIN_SITE_FILES = 2
MIN_STRIPPED_COMMENTS = 5

TMP = os.path.join(ROOT, "build", "test-tmp", "t82-i18n-catalog")


# ================================ 目录（纯文本那一层） ================================

def read_catalog(path):
    """解析目录 -> ({(key, lang): text}, 按 (key, lang) 排序的行表, 原始字节)。"""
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
    table = {(key, lang): value for _n, key, lang, value, _c in rows}
    return table, rows, raw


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
        problems.append("检出字节里有 %d 个 CR：规则是 eol=lf，混进 CR 会让「解析出的条数」"
                        "随 core.autocrlf 变" % raw.count(b"\r"))
    if not raw.endswith(b"\n"):
        problems.append("文件没有以换行收尾")
    if raw.endswith(b"\n\n"):
        problems.append("文件尾部多了一个空行")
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


def source_tr_keys(root=GUI):
    """源码里 tr("...") 字面量取到的 key（剥注释之后扫，所以注释里的例子不算）。"""
    keys = set()
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in sorted(filenames):
            if not name.endswith((".cpp", ".h")):
                continue
            with open(os.path.join(dirpath, name), "r", encoding="utf-8") as handle:
                body = strip_comments(handle.read())
            for match in re.finditer(r"(?<![\w])tr\(\s*\"([^\"]*)\"", body):
                keys.add(match.group(1))
    return keys


def menu_keys_from_names(names):
    return {"menu." + name[len(MENU_PREFIX):] for name in names if name.startswith(MENU_PREFIX)}


def action_keys_from_names(names):
    return {"action." + name[len(ACTION_PREFIX):] for name in names if name.startswith(ACTION_PREFIX)}


def key_set_verdict(asked, present):
    """-> (缺的那几个, 多的那几个)：两个方向都要空。"""
    return sorted(asked - present), sorted(present - asked)


def describe(report):
    """探针那一行读数的可读形式（判词要能一眼看出是语言、目录还是哪一句对不上）。"""
    return ("[I18N] language=%s requested=%s locale=%s fallback=%r catalog=%s entries=%s "
            "skipped=%s notice=%r window_title=%r menu_titles=%r docks=%r status_label=%r"
            % (report["language"], report["requested"], report["locale"], report["fallback"],
               report["catalog"], report["entries"], report["skipped"], report["notice"],
               report["window_title"], report["menu_titles"], report["docks"],
               report["status_label"]))


def describe_key_set(asked, present):
    missing, extra = key_set_verdict(asked, present)
    if not missing and not extra:
        return "key 集合双向相等（%d 个 key）" % len(asked)
    parts = []
    if missing:
        parts.append("代码要而目录没有的 key：%s" % "、".join(missing))
    if extra:
        parts.append("目录有而没人要的 key：%s" % "、".join(extra))
    return "；".join(parts)


# ================================ 判据 2：字面量扫描 ================================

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


def site_regions(body):
    """-> [(调用点名, 左括号位置, 右括号位置)]：调用点的参数区间。"""
    regions = []
    for site in UI_TEXT_SITES:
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
    """-> [(行号, 调用点名, 字面量)]：装着界面文本的文件里，写上屏幕的字面量里的中日韩字符。

    行号是**剥掉注释之后**那个坐标系里的（剥注释会让偏移量平移，所以报原文行号是骗人的）。
    """
    body = strip_comments(read_text(path))
    offenders = []
    for site, open_at, close_at in site_regions(body):
        for start, literal in string_literals(body[open_at:close_at]):
            if CJK.search(literal):
                offenders.append((body.count("\n", 0, open_at + start) + 1, site, literal))
    return offenders


def read_text(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def comment_spans(path):
    body = read_text(path)
    return len(body) - len(strip_comments(body))


# ================================ 窗口探针（活控件那一侧） ================================

def run_probe(**env_overrides):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    env.pop("MMDM_UI_LANG", None)
    env.pop("MMDM_I18N_CATALOG", None)
    env.update(env_overrides)
    argv = [environment.exe, "--window-probe", "--profile", "none",
            "--window-op", "trigger:mmdm_action_new_project"]
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=900, env=env, cwd=ROOT)


def i18n_line(proc):
    for line in proc.stdout.splitlines():
        match = I18N_LINE.match(line.strip())
        if match:
            return match.groupdict()
    raise AssertionError("探针没有打出 [I18N] 那一行：\n%s\n%s"
                         % (proc.stdout[-4000:], proc.stderr[-2000:]))


def probe_blob(proc):
    return proc.stdout + proc.stderr


def env_for(language, catalog_path=None):
    env = {"MMDM_UI_LANG": language}
    if catalog_path is not None:
        env["MMDM_I18N_CATALOG"] = catalog_path
    return env


def status_label_expected(table, code):
    template = text_of(table, "status.language", code)
    return template.replace("%1", text_of(table, "language." + code, code))


class CatalogFileTest(unittest.TestCase):
    """目录本身：纯文本、行尾确定、每条 key 都带英文默认。"""

    def setUp(self):
        self.table, self.rows, self.raw = read_catalog(CATALOG)

    def test_it_is_utf8_text_with_one_row_per_key_and_language(self):
        self.assertNotIn(b"\xef\xbb\xbf", self.raw, "目录不许带 BOM（那会让第一行的 key 多三个字节）")
        self.assertEqual([], catalog_line_ending_problems(self.raw),
                         "行尾有问题（判的是**检出字节**：解析后比结构，判字节就先要有确定行尾）")
        with tempfile.TemporaryDirectory() as tmp:
            crlf = os.path.join(tmp, "catalog.tsv")
            with open(crlf, "wb") as handle:
                handle.write(self.raw.replace(b"\n", b"\r\n"))
            with open(crlf, "rb") as handle:
                problems = catalog_line_ending_problems(handle.read())
            self.assertEqual(1, len(problems),
                             "反证：同一份内容落成 CRLF 之后，行尾检查必须红：%s" % problems)
        problems = []
        for number, key, lang, value, count in self.rows:
            if count != 3:
                problems.append("第 %d 行有 %d 个字段（要 3 个：key<TAB>lang<TAB>text）" % (number, count))
            if not KEY_CHARSET.match(key):
                problems.append("第 %d 行的 key %r 不合形状（只许 A-Za-z0-9_.-）" % (number, key))
            if not lang or not lang.isascii() or not lang.islower():
                problems.append("第 %d 行的语言码 %r 不像语言码（小写 ASCII）" % (number, lang))
            if not value.strip():
                problems.append("第 %d 行的文本是空的（空文本会让 tr() 回落，而回落是另一件事）" % number)
        self.assertEqual([], problems, "目录里有坏行：\n" + "\n".join(problems))
        order = [(key, lang) for _n, key, lang, _v, _c in self.rows]
        self.assertEqual(sorted(order), order,
                         "目录的行没有按 (key, 语言) 排死：同一份内容会排出两种字节")
        self.assertEqual(len(order), len(set(order)), "同一个 (key, 语言) 出现了两次：tr() 只会取第一条")
        without_en = sorted(keys_without_english(self.table))
        self.assertEqual([], without_en,
                         "这些 key 没有英文默认行：回落链的第二段（这一种语言没翻 -> 英文）就没了：%s"
                         % without_en)

    def test_dropping_one_key_names_it_and_a_dropped_english_row_names_it(self):
        """反证：目录少一整条 key（两行）时「缺英文默认」那一族不该误伤别的 key；
        而只删掉一整条 key 的 en 行时，点名的必须正是它。"""
        for victim in sorted(catalog_keys(self.table)):
            trimmed = {(key, lang): value for (key, lang), value in self.table.items()
                       if key != victim}
            self.assertEqual([], sorted(keys_without_english(trimmed)),
                             "删掉 %s 的两行之后，剩下的每一条都还带英文默认行：%s"
                             % (victim, sorted(keys_without_english(trimmed))))
        zh_only = {(key, lang): value for (key, lang), value in self.table.items()
                   if not (key == "dock.help" and lang == "en")}
        self.assertEqual(["dock.help"], sorted(keys_without_english(zh_only)),
                         "只删掉 dock.help 的英文默认行时，点名的必须正是它：%s"
                         % sorted(keys_without_english(zh_only)))

    def test_the_catalog_path_carries_its_own_line_ending_rule(self):
        self.assertTrue(os.path.isfile(os.path.join(ROOT, CATALOG_RULES)),
                        "目录旁边没有自己的 .gitattributes（ADR-0016：规则住在那棵树旁边，不做根通配）")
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
                         "目录的 text 属性不是 set：它没有「确定行尾」这条保证：%s" % here)
        self.assertEqual("lf", here.get("eol"), "目录的行尾规则不是 eol=lf：%s" % here)
        outside = attrs(os.path.join("src", "gui", "shell.cpp"))
        self.assertEqual("unspecified", outside.get("text"),
                         "对照臂失效：连没有规则的源文件也开始有 text 属性了，这条 git 检查就分不出"
                         "「有规则」和「没规则」（%s）" % outside)


class KeySetTest(unittest.TestCase):
    """判据（1）：代码里用到的 key 集合 == 目录里的 key 集合（双向）。"""

    @classmethod
    def setUpClass(cls):
        gui_environment()
        cls.proc = run_probe()
        cls.report = i18n_line(cls.proc)
        cls.action_names = [match.group("name") for match in
                            (ACTION_LINE.match(line.strip()) for line in cls.proc.stdout.splitlines())
                            if match]
        cls.table, _rows, _raw = read_catalog(CATALOG)

    def asked_keys(self):
        """代码里 tr() 取到的 key 集合：三族拼起来的**结果**（前两族按稳定名长出来）。"""
        menu_names = ["mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help"]
        return ((source_tr_keys() - PREFIX_KEYS)
                | action_keys_from_names(self.action_names)
                | menu_keys_from_names(menu_names)
                | {"language." + code for code in CATALOG_LANGUAGES})

    def test_every_asked_key_is_in_the_catalog_and_no_catalog_key_is_unused(self):
        asked = self.asked_keys()
        present = catalog_keys(self.table)
        missing, extra = key_set_verdict(asked, present)
        self.assertEqual([], missing,
                         "代码要而目录里没有的 key（tr() 会把它们渲染成 key 本身）：%s" % missing)
        self.assertEqual([], extra,
                         "目录里有而没有任何调用点的 key（没人用的条目：删掉或用起来）：%s" % extra)
        self.assertEqual(describe_key_set(asked, present),
                         "key 集合双向相等（%d 个 key）" % len(asked),
                         "两个方向都要空才算过")
        self.assertGreaterEqual(len(asked), 28,
                                "取到的 key 太少（%d 个）：扫描或动作清单读空了，这条判据会变成空转"
                                % len(asked))
        self.assertEqual(len(self.action_names), 16,
                         "探针报的动作数变了（%d）：动作那一族的 key 是从它们长出来的" % len(self.action_names))

    def test_deleting_one_key_from_the_catalog_names_that_key(self):
        """反证：目录少一个 key 时，同一个判定必须红并点名那一个。"""
        asked = self.asked_keys()
        present = catalog_keys(self.table)
        for victim in sorted(present):
            trimmed = {key for key in present if key != victim}
            missing, extra = key_set_verdict(asked, trimmed)
            self.assertEqual([victim], missing,
                             "目录删掉 %s 之后，这条判定没有点名它（missing=%s extra=%s）"
                             % (victim, missing, extra))
            self.assertEqual([], extra, "只删 %s 不该产生「没人要」的方向" % victim)

    def test_a_missing_language_row_is_a_separate_verdict(self):
        """少一整行语言（key 还在）时，key 集合那条判据**不会**红 —— 这是它的边界，不是它的漏洞。

        写下这条边界是为了不去假装两条判据合起来管住一切：少一行 en 会让 tr() 在
        「这一种语言没翻」时没有默认句可顶，抓它的是 CatalogFileTest 的 en 行判据。
        """
        asked = self.asked_keys()
        without_en_row = {(key, lang) for key, lang in self.table
                          if not (key == "dock.help" and lang == "en")}
        missing, extra = key_set_verdict(asked, {key for key, _lang in without_en_row})
        self.assertEqual([], missing, "少一行语言时 key 仍在集合里（这条判据不管这一半）：%s" % missing)
        self.assertEqual([], extra, extra)
        self.assertEqual(["dock.help"], sorted(keys_without_english(without_en_row)),
                         "少掉 en 行的那一条要在这里被点名：%s"
                         % sorted(keys_without_english(without_en_row)))


class LiteralScanTest(unittest.TestCase):
    """判据（2）：界面文本的那些调用点上不许有中日韩字面量（best-effort：先剥注释，不做词法分析）。"""

    def test_no_ui_text_site_carries_a_cjk_literal(self):
        offenders = []
        for rel in UI_TEXT_FILES:
            for line, site, literal in cjk_literal_offenders(os.path.join(ROOT, rel)):
                offenders.append("%s:%d [%s] %r" % (rel, line, site, literal))
        self.assertEqual([], offenders,
                         "这些调用点上的文字应该走 tr()（内联字面量对 key 集合那条判据完全隐形）：\n"
                         + "\n".join(offenders))

    def test_the_scan_is_not_scanning_nothing(self):
        """反证 / 防空洞：扫描器必须真的扫到了调用点、真的剥掉了注释、真的看得见字面量。"""
        sites = 0
        stripped = 0
        for rel in UI_TEXT_FILES:
            body = strip_comments(read_text(os.path.join(ROOT, rel)))
            sites += len(site_regions(body))
            spans = comment_spans(os.path.join(ROOT, rel))
            self.assertGreater(spans, 0, "%s 里一条注释都没有：剥注释那一步成了空转" % rel)
            stripped += spans
        self.assertGreaterEqual(stripped, MIN_STRIPPED_COMMENTS,
                                "两个文件里只剥掉了 %d 个字符的注释（下界 %d）：剥注释那一步几乎没干活"
                                % (stripped, MIN_STRIPPED_COMMENTS))
        self.assertGreaterEqual(sites, MIN_SITES,
                                "只扫到 %d 个调用点（下界 %d）：调用点清单与这两个文件对不上了"
                                % (sites, MIN_SITES))
        self.assertEqual(len(UI_TEXT_FILES), MIN_SITE_FILES)
        with tempfile.TemporaryDirectory() as tmp:
            sample = os.path.join(tmp, "shell.cpp")
            with open(sample, "w", encoding="utf-8", newline="\n") as handle:
                handle.write('// 注释里的中文不算：新建工程\n'
                             'void f() { setWindowTitle(QString::fromUtf8("大纲 / Outliner")); }\n')
            hits = cjk_literal_offenders(sample)
            self.assertEqual(1, len(hits), "注入的中文字面量没被扫出来：%r" % hits)
            self.assertEqual(2, hits[0][0], "红的话要点名行号：%r" % (hits,))
            self.assertIn("大纲", hits[0][2])

class LanguageSelectionTest(unittest.TestCase):
    """回落链的行为判据：默认语言取系统区域、点名的语言决定读哪一列、其余一律英文、key 自己兜底。"""

    @classmethod
    def setUpClass(cls):
        gui_environment()
        cls.table, _rows, _raw = read_catalog(CATALOG)

    def probe_report(self, **env_overrides):
        proc = run_probe(**env_overrides)
        self.assertEqual(proc.returncode, 0,
                         "探针必须绿（rc=0）：换语言不许改变任何别的结论\n%s" % probe_blob(proc))
        self.assertNotIn("[FAIL]", proc.stdout, "探针自己判红了：\n%s" % proc.stdout)
        report = i18n_line(proc)
        self.assertEqual("loaded", report["catalog"],
                         "这次注入下目录应当读得到：%s" % describe(report))
        self.assertEqual("0", report["skipped"], "目录里有坏行：%s" % describe(report))
        self.assertEqual("", report["notice"], "目录读到了却还在点名没读到：%s" % describe(report))
        return proc, report

    def test_the_default_language_is_the_one_the_system_locale_asks_for(self):
        _proc, report = self.probe_report()
        locale = report["locale"]
        wanted = "zh" if locale.lower().startswith("zh") else "en"
        self.assertEqual(wanted, report["language"],
                         "默认语言没有跟着系统区域走：locale=%s 期望 language=%s，实际 %s"
                         % (locale, wanted, report["language"]))
        self.assertEqual(locale, report["requested"],
                         "没有点名语言时，「按系统区域」那一格报的就该是系统区域本身：%s" % describe(report))
        base = locale.split("_")[0].split("-")[0]
        if base in CATALOG_LANGUAGES:
            self.assertEqual("", report["fallback"],
                             "系统区域本来就认得出来，不该再点名回落理由：%s" % describe(report))
        else:
            self.assertIn(locale, report["fallback"],
                          "系统区域认不出来时，落英文要说清是因为哪个区域认不出：%s" % describe(report))

    def assert_renders_column(self, report, code, action_names):
        self.assertEqual(code, report["language"], "语言没切过去：%s" % describe(report))
        self.assertEqual(text_of(self.table, "window.title", code), report["window_title"],
                         "窗口标题不是目录里 %s 那一列：%s" % (code, describe(report)))
        self.assertEqual([text_of(self.table, "menu." + name, code)
                          for name in ("file", "edit", "view", "help")],
                         report["menu_titles"].split(","),
                         "菜单标题不是目录里 %s 那一列：%s" % (code, describe(report)))
        self.assertEqual([text_of(self.table, "dock." + name, code)
                          for name in ("outliner", "properties", "help")],
                         report["docks"].split("|"),
                         "面板标题不是目录里 %s 那一列：%s" % (code, describe(report)))
        self.assertEqual(status_label_expected(self.table, code), report["status_label"],
                         "状态栏那一格没说是哪一种语言：%s" % describe(report))
        for name, shown in zip(action_names, report["action_labels"].split("|")):
            wanted = text_of(self.table, "action." + name[len(ACTION_PREFIX):], code)
            self.assertEqual(wanted, shown,
                             "动作 %s 的文本不是目录里 %s 那一列：%r != %r"
                             % (name, code, shown, wanted))

    def action_names_of(self, proc):
        return [match.group("name") for match in
                (ACTION_LINE.match(line.strip()) for line in proc.stdout.splitlines()) if match]

    def test_each_requested_language_renders_that_column(self):
        for code in ("zh", "en"):
            proc, report = self.probe_report(**env_for(code))
            self.assert_renders_column(report, code, self.action_names_of(proc))

    def test_the_language_in_use_is_visible_in_the_window(self):
        for code, name in (("zh", text_of(self.table, "language.zh", "zh")),
                           ("en", text_of(self.table, "language.en", "en"))):
            _proc, report = self.probe_report(**env_for(code))
            self.assertIn(name, report["status_label"],
                          "状态栏那一格（活控件的文本）里看不出用的是哪一种语言：%s" % describe(report))
            self.assertTrue(report["status_label"].strip(),
                            "语言指示不许渲染成空白：%r" % report["status_label"])

    def test_the_menu_titles_stay_the_pinned_english_set_in_both_languages(self):
        """菜单栏的四个标题被既有判据逐字钉死（menus=File,Edit,View,Help）：目录里两列因此相同。"""
        for code in ("zh", "en"):
            _proc, report = self.probe_report(**env_for(code))
            self.assertEqual("File,Edit,View,Help", report["menu_titles"],
                             "menu.* 两列必须逐字相同，否则 menus=File,Edit,View,Help 那批判据会红：%s"
                             % describe(report))
            for name in ("file", "edit", "view", "help"):
                self.assertEqual(text_of(self.table, "menu." + name, "zh"),
                                 text_of(self.table, "menu." + name, "en"),
                                 "menu.%s 两列不相同" % name)

    def test_a_language_without_a_translation_falls_back_to_english(self):
        proc, report = self.probe_report(**env_for("fr"))
        self.assertEqual("en", report["language"],
                         "目录里没有 fr 那一列时必须落到英文：%s" % describe(report))
        self.assertIn("fr", report["fallback"],
                      "落到英文要说清是因为什么：%s" % describe(report))
        self.assert_renders_column(report, "en", self.action_names_of(proc))

    def test_a_missing_catalog_is_visible_and_still_renders(self):
        missing = os.path.join(TMP, "no-such-catalog.tsv")
        proc = run_probe(**env_for("zh", missing))
        report = i18n_line(proc)
        self.assertEqual(proc.returncode, 0,
                         "没有语言目录时窗口不许崩（rc 必须还是 0）：\n%s" % probe_blob(proc))
        self.assertEqual("missing", report["catalog"], "目录明明读不到却报 loaded：%s" % describe(report))
        self.assertEqual("0", report["entries"], "没读到目录却有条目：%s" % describe(report))
        self.assertIn("catalog", report["notice"], "缺目录这件事必须看得见：%s" % describe(report))
        self.assertIn("no-such-catalog.tsv", report["notice"],
                      "缺目录那句话要点名试过哪一条：%s" % describe(report))
        self.assertIn(report["notice"], report["status_label"],
                      "状态栏那一格也要看得见（活控件读数）：%s" % describe(report))
        self.assertEqual("window.title", report["window_title"],
                         "目录读不到时窗口标题该渲染 key 本身（不许空白）：%s" % describe(report))
        self.assertEqual("menu.file,menu.edit,menu.view,menu.help", report["menu_titles"],
                         "目录读不到时菜单标题该渲染 key 本身：%s" % describe(report))
        for field in ("window_title", "menu_titles", "docks", "status_label", "action_labels"):
            self.assertTrue(report[field].strip(), "%s 渲染成了空白" % field)
        for name, shown in zip(self.action_names_of(proc), report["action_labels"].split("|")):
            self.assertEqual("action." + name[len(ACTION_PREFIX):], shown,
                             "目录读不到时动作 %s 该渲染 key 本身：%r" % (name, shown))

    def test_a_key_missing_from_the_catalog_renders_the_key_itself(self):
        os.makedirs(TMP, exist_ok=True)
        victim = "dock.help"
        trimmed = os.path.join(TMP, "catalog-without-%s.tsv" % victim)
        with open(CATALOG, "r", encoding="utf-8") as handle:
            everything = handle.readlines()
        kept = [line for line in everything if not line.startswith(victim + "\t")]
        self.assertEqual(len(everything) - 2, len(kept),
                         "自检失败：%s 在目录里应当正好两行（zh / en），实际删掉了 %d 行"
                         % (victim, len(everything) - len(kept)))
        with open(trimmed, "w", encoding="utf-8", newline="\n") as handle:
            handle.writelines(kept)
        proc, report = self.probe_report(**env_for("en", trimmed))
        docks = report["docks"].split("|")
        self.assertEqual(victim, docks[2],
                         "目录里删掉 %s 之后，面板标题该渲染 key 本身而不是空白：%s" % (victim, docks))
        self.assertEqual([text_of(self.table, "dock." + name, "en") for name in ("outliner", "properties")],
                         docks[:2], "只删一个 key 不该动另外两个面板：%s" % docks)
        self.assertEqual(str(len(self.table) - 2), report["entries"],
                         "删掉 %s 的两行之后目录的条目数应该少 2：%s" % (victim, describe(report)))


class CatalogReachabilityTest(unittest.TestCase):
    """目录在运行期就在 exe 旁边，而且就是入库那一份。"""

    def test_the_catalog_next_to_the_exe_is_the_tracked_one(self):
        environment = gui_environment()
        deployed = os.path.join(os.path.dirname(environment.exe), "i18n", "catalog.tsv")
        self.assertTrue(os.path.isfile(deployed),
                        "exe 旁边没有 i18n/catalog.tsv：tr() 在运行期按 applicationDirPath() 找它，"
                        "构建必须把目录部署到那里（src/gui/CMakeLists.txt）")
        with open(deployed, "rb") as handle:
            got = handle.read()
        with open(CATALOG, "rb") as handle:
            want = handle.read()
        self.assertEqual(want, got,
                         "部署的那一份与入库的那一份不是同一份字节：改文案会看不到效果（或看到旧效果）")


if __name__ == "__main__":
    unittest.main(verbosity=2)
