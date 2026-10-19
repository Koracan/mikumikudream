#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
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
# README 那几条 notice 的 key 从端口那份契约长出来，目录不自己声明。
from test_92_control_port import NOTICE_IDS  # noqa: E402
import portable_common as common  # noqa: E402

import tmp_root

GUI = os.path.join(ROOT, "src", "gui")
CATALOG_REL = os.path.join("i18n", "catalog.tsv")
CATALOG = os.path.join(ROOT, CATALOG_REL)
CATALOG_RULES = os.path.join("i18n", ".gitattributes")

UI_TEXT_SITES = (
    "setWindowTitle", "addMenu", "new QMenu", "add_menu",
    "addAction", "new QAction",
    "addDockWidget", "new QDockWidget",
    "new QPushButton", "new QLabel", "setText", "setHeaderLabels",
    "setStatusTip", "setToolTip", "setFormat",
)

README_SOURCES = (os.path.join("tools", "pack_portable.py"),
                  os.path.join("tools", "portable_common.py"))

SCAN_FILES = (
    os.path.join("src", "gui", "control_port.cpp"),
    os.path.join("src", "gui", "file_dialogs.cpp"),
    os.path.join("src", "gui", "console_panel.cpp"),
    os.path.join("src", "gui", "entry_commands.cpp"),
    os.path.join("src", "gui", "outliner.cpp"),
    os.path.join("src", "gui", "properties_panel.cpp"),
    os.path.join("src", "gui", "shell.cpp"),
    os.path.join("src", "gui", "timeline_panel.cpp"),
)

# 这几个文件里文案先落成值、后面才 setText，所以按整文件扫（剥注释后带中日韩字符的字面量都红）。
WHOLE_FILE_FILES = (
    os.path.join("src", "gui", "outliner.cpp"),
    os.path.join("src", "gui", "properties_panel.cpp"),
    os.path.join("src", "gui", "timeline_panel.cpp"),
)

EXEMPT_UI_TEXT = ()
CODE_LANGUAGES = ("en", "zh")

CJK = re.compile("[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")
KEY_CHARSET = re.compile(r"^[A-Za-z0-9_.-]+$")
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

#: 防空洞下界：扫到的调用点 / 剥掉的注释字符至少要有这么多，否则「扫了个空」也算绿。
#: MIN_STRIPPED_COMMENTS 的出处是保留集在册条数：注释清理之后 src/ 只剩 71 条推不出来的事实，
#: 落在本模块这几份界面文本文件里的合计 176 个字符（一次实测普查）。下界取 170 留余量：
#: 它判的是「保留条还在、剥注释还剥得动」，不再靠「树里注释多」成立；剥法本身由调用处那条注入样本判。
MIN_SITES = 40
MIN_STRIPPED_COMMENTS = 170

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


def read_text(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def comment_spans(path):
    body = read_text(path)
    return len(body) - len(strip_comments(body))


def source_tr_keys(root=GUI):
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


def key_set_verdict(asked, present):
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
    head = block["head"]
    titles = block["titles"]
    return ("[I18N] %s language=%s requested=%s locale=%s fallback=%r catalog=%s entries=%s "
            "skipped=%s notice=%r window_title=%r menu_titles=%r docks=%r status_label=%r panels=%r"
            % (head["tag"], head["language"], head["requested"], head["locale"], head["fallback"],
               head["catalog"], head["entries"], head["skipped"], head["notice"],
               titles.get("window_title"), titles.get("menu_titles"), titles.get("docks"),
               titles.get("status_label"), block.get("panels", {})))



def string_literals(text):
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
    body = strip_comments(read_text(path))
    offenders = []
    for site, open_at, close_at in site_regions(body):
        for start, literal in string_literals(body[open_at:close_at]):
            if CJK.search(literal):
                offenders.append((body.count("\n", 0, open_at + start) + 1, site, literal))
    return offenders


def whole_file_cjk_literals(path):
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
    names = []
    for entry in sorted(os.listdir(GUI)):
        if not entry.endswith(".cpp"):
            continue
        body = strip_comments(read_text(os.path.join(GUI, entry)))
        if site_regions(body):
            names.append(os.path.join("src", "gui", entry))
    return names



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

    @classmethod
    def setUpClass(cls):
        gui_environment()
        cls.proc = run_probe()
        cls.table, _rows, _raw = read_catalog()
        cls.action_names = action_names_of(cls.proc)
        cls.component_names = component_names_of(cls.proc)

    def asked_keys(self):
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
        self.assertEqual(len(self.action_names), 20,
                         "the number of actions the probe reports changed (%d): the keys of the action and action_tip families grow out of them"
                         % len(self.action_names))
        self.assertEqual(sorted(self.component_names),
                         sorted(["px", "py", "pz", "rx", "ry", "rz", "rw"]),
                         "the component names the probe reports have changed: the keys of the property-panel family grow out of them")

    def test_deleting_one_key_from_the_catalog_names_that_key(self):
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
        asked = self.asked_keys()
        without_en_row = {(key, lang) for key, lang in self.table
                          if not (key == "dock.help" and lang == "en")}
        missing, extra = key_set_verdict(asked, {key for key, _lang in without_en_row})
        self.assertEqual([], missing, "when one language row is missing the key is still in the set (this criterion does not own that half): %s" % missing)
        self.assertEqual([], extra, extra)
        self.assertEqual(["dock.help"], sorted(keys_without_english(without_en_row)),
                         "the entry that lost its en row has to be named here: %s"
                         % sorted(keys_without_english(without_en_row)))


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
        self.assertNotEqual(before["panels"]["timeline_data"], after["panels"]["timeline_data"],
                            "the timeline cell did not repaint after the click: %r" % after["panels"]["timeline_data"])
        proc2, blocks2 = self.probe(**env_for("zh", clicks=2))
        back = blocks2["window i18n after-clicks clicks=2"]
        self.assertEqual("zh", back["head"]["language"],
                         "after two clicks it has to be back to Chinese: %s" % describe(back))
        self.assertEqual(proc.returncode, proc2.returncode,
                         "clicking a language must not change the conclusion of the probe (the two rc must be the same)")

    def test_the_language_cell_is_a_button_and_the_click_is_a_real_click(self):
        _proc, block = self.loaded(**env_for("zh"))
        self.assertIn("语言：", block["titles"]["status_label"],
                      "the status bar cell does not say which language is in use now: %s" % describe(block))
        _proc2, blocks = self.probe(**env_for("zh", clicks=1))
        self.assertIn("Language:", blocks["window i18n after-clicks clicks=1"]["titles"]["status_label"],
                      "after one click that cell did not switch to the wording of the other language: %s"
                      % describe(blocks["window i18n after-clicks clicks=1"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
