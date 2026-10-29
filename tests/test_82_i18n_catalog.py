#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""票 15：删了 2 条。「装了模型的会话下面板也渲染目录列」与「渲染的面板就是目录行」是同一件坏事（多一处帧字面量的措辞假设）；「语言格是一个按钮、点击是真的点击」与「点一下语言格立即重绘」是同一件坏事的第二次判决，且窗口控件那一半归 09/10。i18n 完整性（每个 key 在每种语言都在）原样留下。重新立的条件：出现一条只有旧的一条能判的目录漂移。

第二轮（误咬表）：又删了 4 条（动作数 23 与 7 个分量名、它的反证、File/Edit/View/Help 那组目录值、dock.help 这个 key 名）。「每个被问到的 key 都在目录里」现在没有守卫（由 test_141 的语言/行向覆盖）；重新立的条件：那件事有一格读数能判。

票 14（文本 / i18n）：pose 行那句 needle（no session yet）改判「渲染出来的 pose 格 == 产品自己报的 [PROPS] pose_line
读数」；catalog_without 的自检不再数删了几行（zh / en 各一行），只判那一行真被删掉了。重新立的条件：目录多出
一种语言要按行数对账，或产品给 pose 行一格 code。"""
import ast
import io
import os
import re
import subprocess
import sys
import tokenize
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_13_gui_shell import gui_environment  # noqa: E402
# README 那几条 notice 的 key 从端口那份契约长出来，目录不自己声明。
from test_92_control_port import NOTICE_IDS  # noqa: E402
import portable_common as common  # noqa: E402

import tmp_root

CATALOG_REL = os.path.join("i18n", "catalog.tsv")
CATALOG = os.path.join(ROOT, CATALOG_REL)
CATALOG_RULES = os.path.join("i18n", ".gitattributes")

README_SOURCES = (os.path.join("tools", "pack_portable.py"),
                  os.path.join("tools", "portable_common.py"))

CODE_LANGUAGES = ("en", "zh")

KEY_CHARSET = re.compile(r"^[A-Za-z0-9_.-]+$")
KEY_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+")
ACTION_PREFIX = "mmdm_action_"
MENU_PREFIX = "mmdm_menu_"
MENU_NAMES = ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")

PREFIX_KEYS = {"action.", "action_tip.", "menu.", "prop.component.",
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

TMP = tmp_root.tmp_dir("t82-i18n-catalog")


def read_catalog(path=CATALOG):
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
    return {key for key, _lang in table if (key, "en") not in table}


def catalog_line_ending_problems(raw):
    problems = []
    if b"\r" in raw:
        problems.append("the checked-out bytes hold %d CR: the rule is eol=lf, a CR mixed in makes "
                        "the parsed row count change with core.autocrlf" % raw.count(b"\r"))
    if not raw.endswith(b"\n"):
        problems.append("the file does not end with a newline")
    if raw.endswith(b"\n\n"):
        problems.append("the file ends with one blank line too many")
    return problems



def strip_comments(text):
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
    return {common.WALKTHROUGH_NOTE_PREFIX + key_suffix(name, ACTION_PREFIX)
            for name in names if name.startswith(ACTION_PREFIX)}


def control_port_note_keys(ids):
    return {common.CONTROL_PORT_NOTE_PREFIX + name for name in ids}


def python_string_literals(path):
    with open(path, "r", encoding="utf-8") as handle:
        source = handle.read()
    found = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.STRING:
            continue
        try:
            found.append(ast.literal_eval(token.string))
        except (ValueError, SyntaxError):
            continue
    return found


def packager_readme_keys(root=ROOT):
    keys = set()
    for rel in README_SOURCES:
        for literal in python_string_literals(os.path.join(root, rel)):
            if isinstance(literal, str) and re.fullmatch(r"readme\.[A-Za-z0-9_.-]+", literal):
                keys.add(literal)
    return keys - PREFIX_KEYS


def rendered_cells(block):
    """产品自己渲染出来的那几格：(哪一格, 那一格的文本)。"""
    cells = []
    titles = block.get("titles") or {}
    for field in ("window_title", "menu_titles", "docks", "status_label", "action_labels"):
        for piece in re.split(r"[|,]", titles.get(field) or ""):
            if piece.strip():
                cells.append((field, piece.strip()))
    for name, text in sorted((block.get("tips") or {}).items()):
        cells.append(("tip " + str(name), str(text)))
    for key, value in sorted((block.get("panels") or {}).items()):
        cells.append(("panel " + str(key), str(value)))
    return cells


def raw_key_problems(cells, keys):
    """渲染出来的那一格不许就是目录里的键：tr() 在目录里找不到那一行时渲染的就是键本身。"""
    problems = []
    for where, text in cells:
        for token in KEY_TOKEN.findall(text or ""):
            if token in keys:
                problems.append("%s renders the key itself (%r): the window asked for that key and the"
                                " catalog had no row for it, so a reader sees a dot-path instead of a sentence"
                                % (where, token))
    return problems


def pose_line_readings(proc):
    """产品自己写在 [PROPS] 那一行里的 pose 行：pose_line= 之后到行尾。"""
    marker = " pose_line="
    readings = []
    for line in (proc.stdout or "").splitlines():
        if not line.startswith("[PROPS] window op "):
            continue
        at = line.find(marker)
        if at >= 0:
            readings.append(line[at + len(marker):])
    return readings


def pose_line_problems(proc, rendered):
    """面板那一格与产品自己报的 pose 行对账：这一格退化成界面文案时在 rendered 上红。"""
    readings = pose_line_readings(proc)
    if not readings:
        return ["the probe printed no [PROPS] pose_line reading: the rendered pose cell has nothing to be"
                " compared with"]
    if rendered in readings:
        return []
    return ["the properties panel renders %r while the product's own pose line is %r (the panel is not showing"
            " the session's own diagnosis)" % (rendered, readings[-1])]


def row_pattern(row):
    """目录那一行是一句带 %1..%3 的句子：把占位符换成任意一段值，剩下的字面必须一字不差。"""
    parts = re.split(r"%\d", row)
    #   占位符可以是空的（没有当前模型时 model '%1' 里那个名字就是空的）。
    return re.compile("^" + ".*?".join(re.escape(part) for part in parts) + "$", re.S)


def row_problems(table, code, key, rendered, what):
    row = text_of(table, key, code)
    if row_pattern(row).match(rendered):
        return []
    return ["%s renders %r while the %s row of the catalog is %r with its values filled in"
            % (what, rendered, code, row)]


def describe(block):
    head = block["head"]
    titles = block["titles"]
    return ("[I18N] %s language=%s requested=%s locale=%s fallback=%r catalog=%s entries=%s "
            "skipped=%s notice=%r window_title=%r menu_titles=%r docks=%r status_label=%r panels=%r"
            % (head["tag"], head["language"], head["requested"], head["locale"], head["fallback"],
               head["catalog"], head["entries"], head["skipped"], head["notice"],
               titles.get("window_title"), titles.get("menu_titles"), titles.get("docks"),
               titles.get("status_label"), block.get("panels", {})))



def trigger(action):
    return "mmdm.invoke_operator('trigger_action', action=%r)" % action


DEFAULT_SCRIPT = (trigger("mmdm_action_new_project"),)


def write_script(source):
    """这一跑的输入是一份脚本文件（探针只收文件，不收内联源码）。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "i18n-probe.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("import mmdm\n" + source)
    return path


def run_probe(lines=DEFAULT_SCRIPT, **env_overrides):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_UI_LANG", "MMDM_I18N_CATALOG", "MMDM_UI_LANG_CLICKS"):
        env.pop(name, None)
    env.update(env_overrides)
    script = write_script("".join(line + "\n" for line in lines))
    argv = [environment.exe, "python", "--profile", "none", "--script", script]
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)


def probe_blob(proc):
    return proc.stdout + proc.stderr


def i18n_blocks(proc):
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

class KeySetTest(unittest.TestCase):
    """对账只剩一向：产品自报的那几族键都要有目录行。

    换形前它还有反向那一向——「目录里有、但没有调用点要用」——那一向的另一边是 src/gui 里 tr("...") 的
    调用点，读源码）。换形后判不了什么：一条没人用的目录行不再被任何判据点名。正向这一向的
    两项来源都还在射程内：探针自报的名字族（动作、菜单、分量、语言、提示行）与本机工具里的登记；而窗口
    真的把某个键渲染到屏幕上这件事，由 LanguageSelectionTest 里那条 raw-key 判据点名。
    """

    @classmethod
    def setUpClass(cls):
        gui_environment()
        cls.proc = run_probe()
        cls.table, _rows, _raw = read_catalog()
        cls.action_names = action_names_of(cls.proc)
        cls.component_names = component_names_of(cls.proc)

    def dialog_keys(self):
        """对话框的键：探针从不打开对话框，所以这份名单按 kind 手写在这里，与 src/session 的 FileDialogKind 同宽。"""
        kinds = ("open-model", "open-motion", "open-project", "save-project", "export-baked-vmd")
        return ({"dialog.%s.caption" % kind for kind in kinds}
                | {"dialog.filter.model", "dialog.filter.motion", "dialog.filter.project", "dialog.filter.all"})

    def asked_keys(self):
        return (action_keys_from_names(self.action_names)
                | menu_keys_from_names()
                | component_keys_from_names(self.component_names)
                | {"language." + code for code in CODE_LANGUAGES}
                | packager_readme_keys()
                | walkthrough_note_keys(self.action_names)
                | control_port_note_keys(NOTICE_IDS)
                | self.dialog_keys())

    def test_every_asked_key_has_an_english_row(self):
        missing = sorted(key for key in self.asked_keys() if (key, "en") not in self.table)
        self.assertEqual([], missing,
                         "the window asks for these keys and the catalog carries no English row for them "
                         "(tr() would render the key itself): %s" % missing)
        missing_zh = sorted(key for key in self.asked_keys() if (key, "zh") not in self.table)
        self.assertEqual([], missing_zh,
                         "these asked keys have an English row but no Chinese one, so switching the language "
                         "falls back to English: %s" % missing_zh)

class LanguageSelectionTest(unittest.TestCase):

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
                          ("structure", "properties", "help")],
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
        problems = raw_key_problems(rendered_cells(block), catalog_keys(case.table))
        case.assertEqual(problems, [],
                         "the window rendered keys instead of sentences (a key it asks for has no row in the"
                         " catalog):\n" + "\n".join(problems))

    def test_each_requested_language_renders_that_column(self):
        for code in ("zh", "en"):
            proc, block = self.loaded(**env_for(code))
            self.assert_renders_column(self, block, code, action_names_of(proc))

    def test_the_rendered_panels_are_the_catalog_rows(self):
        for code in ("zh", "en"):
            proc, block = self.loaded(**env_for(code))
            panels = block["panels"]
            #   票 04：程序一起来就有一份空工程，所以时间视图那一格念的是 time_view.data（帧 + cache + 身份），
            #   属性面板那一格念的是 prop.state.model（没有当前模型时它的值是"没有"，不是空名字）。
            problems = row_problems(self.table, code, "time_view.data", panels["time_view_data"], "the time view cell")
            #   探针把面板那一格的多行读成一格，行与行之间是 "|"：这里要的是第一行（模型那一格）。
            first_line = re.split(r"[|\n]", panels["properties_state"] or "")[0]
            problems += row_problems(self.table, code, "prop.state.model", first_line, "the properties-panel cell")
            self.assertEqual([], problems,
                             "these cells are not the %s column of the catalog with their own values filled in: %r"
                             % (code, panels))
            self.assertEqual(text_of(self.table, "time_view.play_tooltip", code), panels["time_view_play_tip"],
                             "the tooltip of the play button is not the %s column of the catalog: %r"
                             % (code, panels["time_view_play_tip"]))
            self.assertEqual(text_of(self.table, "export.progress.tooltip", code),
                             panels["progress_tip"],
                             "the tooltip of the progress cell is not the %s column of the catalog: %r"
                             % (code, panels["progress_tip"]))
            self.assertEqual(text_of(self.table, "time_view.play", code), panels["time_view_play"],
                             "the text of the play button is not the %s column of the catalog: %r" % (code, panels["time_view_play"]))
            #   帧号那一格现在是输入框：它的文案是提示（目录里那一行），不是帧号本身。
            self.assertEqual(text_of(self.table, "time_view.frame_tooltip", code),
                             panels["time_view_frame_tip"],
                             "the tooltip of the frame box is not the %s column of the catalog: %r"
                             % (code, panels["time_view_frame_tip"]))
            self.assertEqual(text_of(self.table, "time_view.filter_all", code),
                             panels["time_view_filter"],
                             "the text of the row filter switch is not the %s column of the catalog: %r"
                             % (code, panels["time_view_filter"]))
            problems = pose_line_problems(proc, panels["properties_pose"])
            self.assertEqual([], problems,
                             "the pose cell of the %s panel is not the product's own pose line:\n%s"
                             % (code, "\n".join(problems)))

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
        self.assertEqual("time_view.data", panels["time_view_data"],
                         "when the catalog cannot be read, the time view cell has to render the key itself: %r"
                         % panels["time_view_data"])

    def catalog_without(self, victim):
        """把那一行从目录的副本里删掉：产品照常读一份目录，只是少了这一行。"""
        os.makedirs(TMP, exist_ok=True)
        trimmed = os.path.join(TMP, "catalog-without-%s.tsv" % victim)
        with open(CATALOG, "r", encoding="utf-8") as handle:
            everything = handle.readlines()
        kept = [line for line in everything if not line.startswith(victim + "\t")]
        self.assertLess(len(kept), len(everything),
                        "self-check failed: %s has no row in the catalog, so nothing was taken out" % victim)
        with open(trimmed, "w", encoding="utf-8", newline="\n") as handle:
            handle.writelines(kept)
        return trimmed

    def test_clicking_the_language_cell_repaints_with_no_restart(self):
        proc, blocks = self.probe(**env_for("zh", clicks=1))
        self.assertIn("window i18n after-clicks clicks=1", blocks,
                      "after the click the probe has to print a second block of readings (after-clicks): %s" % sorted(blocks))
        before = blocks["window i18n"]
        after = blocks["window i18n after-clicks clicks=1"]
        self.assertEqual("zh", before["head"]["language"], "before the click it has to be Chinese: %s" % describe(before))
        self.assertEqual("en", after["head"]["language"],
                         "after one click it has to be English (the same process, no restart allowed): %s" % describe(after))
        for field in ("menu_titles", "docks", "status_label", "action_labels"):
            self.assertNotEqual(before["titles"][field], after["titles"][field],
                                "%s did not change after one click: switching the language has to be visible at once" % field)
        self.assertEqual(status_label_expected(self.table, "en"), after["titles"]["status_label"],
                         "the status bar cell did not repaint after the click: %s" % describe(after))
        self.assert_renders_column(self, after, "en", list(before["tips"]))
        self.assertEqual(text_of(self.table, "export.progress.tooltip", "en"),
                         after["panels"]["progress_tip"],
                         "the progress-bar tooltip did not repaint after the click: %r" % after["panels"]["progress_tip"])
        self.assertNotEqual(before["panels"]["time_view_data"], after["panels"]["time_view_data"],
                            "the time view cell did not repaint after the click: %r" % after["panels"]["time_view_data"])
        proc2, blocks2 = self.probe(**env_for("zh", clicks=2))
        back = blocks2["window i18n after-clicks clicks=2"]
        self.assertEqual("zh", back["head"]["language"],
                         "after two clicks it has to be back to Chinese: %s" % describe(back))
        self.assertEqual(proc.returncode, proc2.returncode,
                         "clicking a language must not change the conclusion of the probe (the two rc must be the same)")

if __name__ == "__main__":
    unittest.main(verbosity=2)
