#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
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


def missing_keys(asked, present):
    return sorted(asked - present)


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
    argv = [environment.exe, "window_probe", "--profile", "none", "--script", script]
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
    调用点，读源码（ADR-0045）。换形后判不了什么：一条没人用的目录行不再被任何判据点名。正向这一向的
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

    def asked_keys(self):
        return (action_keys_from_names(self.action_names)
                | menu_keys_from_names()
                | component_keys_from_names(self.component_names)
                | {"language." + code for code in CODE_LANGUAGES}
                | packager_readme_keys()
                | walkthrough_note_keys(self.action_names)
                | control_port_note_keys(NOTICE_IDS))

    def test_every_asked_key_is_in_the_catalog(self):
        asked = self.asked_keys()
        present = catalog_keys(self.table)
        missing = missing_keys(asked, present)
        self.assertEqual([], missing,
                         "keys the code asks for and the catalog does not have (tr() renders the key itself for them): %s" % missing)
        self.assertGreaterEqual(len(asked), 70,
                                "too few keys were picked up (%d): the scan or the action/component list came back empty, this criterion would spin idle"
                                % len(asked))
        self.assertEqual(len(self.action_names), 23,
                         "the number of actions the probe reports changed (%d): the keys of the action and action_tip families grow out of them"
                         % len(self.action_names))
        self.assertEqual(sorted(self.component_names),
                         sorted(["px", "py", "pz", "rx", "ry", "rz", "rw"]),
                         "the component names the probe reports have changed: the keys of the property-panel family grow out of them")

    def test_deleting_one_key_from_the_catalog_names_that_key(self):
        asked = self.asked_keys()
        present = catalog_keys(self.table)
        for victim in sorted(asked):
            trimmed = {key for key in present if key != victim}
            self.assertEqual([victim], missing_keys(asked, trimmed),
                             "after deleting %s from the catalog, this verdict did not name it" % victim)

    def test_a_missing_language_row_is_a_separate_verdict(self):
        asked = self.asked_keys()
        without_en_row = {(key, lang) for key, lang in self.table
                          if not (key == "dock.help" and lang == "en")}
        self.assertEqual([], missing_keys(asked, {key for key, _lang in without_en_row}),
                         "when one language row is missing the key is still in the set (this criterion does not own that half)")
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
            proc = run_probe(lines=("mmdm.invoke_operator('open_model', path=%r)" % FIXTURE_MODEL,
                                    "mmdm.invoke_operator('open_motion', path=%r)" % FIXTURE_MOTION),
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

    def catalog_without(self, victim):
        """把那一行从目录的副本里删掉：产品照常读一份目录，只是少了这一行。"""
        os.makedirs(TMP, exist_ok=True)
        trimmed = os.path.join(TMP, "catalog-without-%s.tsv" % victim)
        with open(CATALOG, "r", encoding="utf-8") as handle:
            everything = handle.readlines()
        kept = [line for line in everything if not line.startswith(victim + "\t")]
        self.assertEqual(len(everything) - 2, len(kept),
                         "self-check failed: %s has to be exactly two rows in the catalog (zh / en), %d rows were deleted"
                         % (victim, len(everything) - len(kept)))
        with open(trimmed, "w", encoding="utf-8", newline="\n") as handle:
            handle.writelines(kept)
        return trimmed

    def test_a_key_missing_from_the_catalog_renders_the_key_itself(self):
        victim = "dock.help"
        trimmed = self.catalog_without(victim)
        _proc, block = self.loaded(**env_for("en", trimmed))
        docks = block["titles"]["docks"].split("|")
        self.assertEqual(victim, docks[2],
                         "after deleting %s from the catalog, the dock title has to render the key itself instead of blank: %s" % (victim, docks))
        self.assertEqual([text_of(self.table, "dock." + name, "en") for name in ("outliner", "properties")],
                         docks[:2], "deleting one key must not move the other two docks: %s" % docks)
        self.assertEqual(str(len(self.table) - 2), block["head"]["entries"],
                         "after deleting the two rows of %s the entry count of the catalog has to drop by 2: %s" % (victim, describe(block)))
        # 上面那一格是「这一行真的没了」，这里是它的后果：窗口渲染出来的那一格不许是键本身。同一个读数既
        # 当反证（键表里有 victim ⇒ 红并点名）又当对照臂（把 victim 从键表里拿掉 ⇒ 一声不响）。
        problems = raw_key_problems(rendered_cells(block), catalog_keys(self.table))
        self.assertTrue(problems, "a key the window asks for and the catalog no longer has stayed green")
        self.assertIn(victim, "\n".join(problems))
        self.assertEqual(raw_key_problems(rendered_cells(block),
                                          {key for key in catalog_keys(self.table) if key != victim}),
                         [], "the control arm: with the victim out of the key table nothing is named, so what"
                         " the arm above names is that one missing row")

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
