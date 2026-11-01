#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: the menu row it presses is built by the shell, so the press needs one mmdm_gui launch;
#   this module spends exactly that one launch and reads the menu block around it.
"""票 08：编辑菜单那一行接到「生成控制器」，会话动作的声明多出一格可见性。

判据只判产品面：窗口自己报的那张菜单表（稳定名 / 菜单 / 落点 / 显示文本）、按一下之后那一步
自己报的 `command=` 与脚本答案里的 `landed`、`ik_graph` 那条读数的五格、两份机读出口
（`--api-json` 的注册表与 `--help` 的入口表）、随包那两份文档用同一个渲染器渲出来的字节、
目录的字节，以及声明表自己的那一格（`session_state_shape_test.exe` 的器械读数）。
不读 src/ 下的任何文本。

本模块起一次窗口程序（`mmdm_gui python --script`，整跑一处 zh 文案）：菜单那一行的显示文本与
"这一行真的落成哪条算子"只住在那扇窗里。预算那一行在 tests/window_ledger.py，那是主控的边界，
所以这里没有 WINDOW-MODULE 那一行；欠的那一笔写在票面的 Comments 里。

判不了什么（写清，不改宽成永远绿）：
* 第二份按名字的名单若与声明那一格逐行写得一模一样，产品面看不出那是第二份 —— 这里判的是
  「注册表报的可见性 == 声明那一格」这条契约本身（两份来源一旦漂开就红）。
* 随包那两份文档由**窗口程序**的出口渲染，本模块读的是同一个注册表在命令行程序上的出口
  （两个前端装的是同一份会话模块）。窗口程序自己那张入口表的两向对账在 test_87。
* 菜单那一行背后的生成行为（生成了几条、极向量取在哪）归 test_242；这里只判这一行落到它身上。
"""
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

from test_13_gui_shell import gui_environment  # noqa: E402
from test_59_window_wiring import ACTION_LINE, MENU_ROW, STEP  # noqa: E402
from door_support import door  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

import api_doc  # noqa: E402
import api_doc_internal  # noqa: E402
import instrument_self_report as instrument  # noqa: E402
import test_82_i18n_catalog as i18n_catalog  # noqa: E402
from control_port_support import run_code  # noqa: E402
import tmp_root  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
SHAPE_UNIT = os.path.join(BUILD, "session_state_shape_test.exe")
SHAPE_HINT = ("build it first (mise run build): the target is session_state_shape_test, declared in the test"
              " tier of src/operators/CMakeLists.txt")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "arms-without-ik.pmx")
MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")
TMP = tmp_root.tmp_dir("t246-menu-row")

ACTION = "mmdm_action_build_controllers"
OPERATOR = "build_controllers"
OLD_ACTION = "mmdm_action_build_ik_graph"
OLD_OPERATOR = "build_ik_graph"
MENU = "mmdm_menu_edit"
NEW_LABEL_ZH = "生成控制器"
NEW_LABEL_EN = "Build Controllers"
OLD_LABEL_ZH = "从模型生成 IK 约束"
OLD_LABEL_EN = "Build IK Graph from Model"
#   旧理由的两个写法（英文说明与中文状态提示各一份）；它不许再出现在任何说明里。
ACCOUNT_REASON = ("takeover account", "接管账")
#   票 04/05/07 那四条新行：可见性那一格不许把它们顺手收进内部。
STILL_VISIBLE = ("controller_value", "set_controller_value", "build_controllers", "collapse_controllers")
#   声明成 internal 的三条：只填会话的那一半，以及窗口自己的控件按名跑的两条取消（取消导出、丢掉候选姿态）——
#   这两条不占可见面，脚本仍可按名调用。
INTERNAL = tuple(sorted((OLD_OPERATOR, "cancel_export", "discard_candidate_pose")))
#   一份图要被叫"完整"，模型得声明不止一条自带 IK（否则两面无从区分）。
LEAST_MODEL_IK = 2
#   写整份图的那一面（可见，命令行）与快照那条每次只写一条的入口（票面点名的那两条路）。
WHOLE_GRAPH_ENTRY = "ik_graph_from_model"
SNAPSHOT_ENTRY = "fk_to_ik"
GRAPH_WRITERS = (WHOLE_GRAPH_ENTRY, SNAPSHOT_ENTRY)
CONSTRAINT_INDEX = re.compile(r"constraint\.(\d+)\.")
CONSTRAINT_COUNT = re.compile(r"wrote (?P<path>\S+) \((?P<bytes>\d+) bytes?, (?P<constraints>\d+) constraint")
TIP_LINE = re.compile(r'^\[I18N\] .*? tip (?P<name>\S+)="(?P<text>.*)"$')
TAG = re.compile(r"^(?P<tag>[A-Z]+) (?P<json>\{.*\})$")
INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG_CLICKS",)

SCRIPT = """
import json
import mmdm

a = mmdm.invoke_operator('trigger_action', action=@ACTION@)
data = a.get('data') or {}
print('TRIGGER ' + json.dumps({'ok': bool(a.get('ok')), 'landed': data.get('landed'),
                               'action': data.get('action')}, sort_keys=True))
d = mmdm.invoke_operator('ik_graph')['data']
print('GRAPH ' + json.dumps({name: d[name] for name in
                             ('ik_graph_constraints', 'ik_graph_derived', 'ik_graph_generated',
                              'ik_graph_driven_frames', 'ik_graph_source')}, sort_keys=True))
""".replace("@ACTION@", repr(ACTION))


def fold(text, limit=1600):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def clean_environment(**overrides):
    env = dict(os.environ)
    for name in INJECTIONS + ("MMDM_UI_LANG",):
        env.pop(name, None)
    env.update(overrides)
    return env


def relative(path):
    try:
        return os.path.relpath(path, ROOT)
    except ValueError:
        return path


_WORLD = {}


def window_reading():
    """那一次窗口启动的全部读数（整跑只有这一次：菜单表只住在那扇窗里）。"""
    if "window" in _WORLD:
        return _WORLD["window"]
    os.makedirs(TMP, exist_ok=True)
    script = os.path.join(TMP, "menu-row.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    environment = gui_environment()
    env = clean_environment(MMDM_UI_LANG="zh", QT_QPA_PLATFORM="offscreen",
                            MMDM_DATA_DIR=os.path.join(TMP, "data"))
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    proc = subprocess.run([environment.exe, "python", "--profile", "none", "--script", script,
                           "--model", relative(MODEL), "--motion", relative(MOTION)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)
    blob = (proc.stdout or "") + (proc.stderr or "")
    actions, menu_rows, steps, tips = {}, {}, {}, {}
    for line in (proc.stdout or "").splitlines():
        stripped = line.strip()
        action = ACTION_LINE.match(stripped)
        menu = MENU_ROW.match(stripped)
        step = STEP.match(stripped)
        tip = TIP_LINE.match(stripped)
        if action is not None:
            actions[action.group("name")] = action.groupdict()
        elif menu is not None and not menu.group("tag"):
            menu_rows[menu.group("name")] = menu.groupdict()
        elif step is not None:
            steps[step.group("op")] = step.groupdict()
        elif tip is not None:
            tips[tip.group("name")] = tip.group("text")
    tagged = {}
    for line in (proc.stdout or "").splitlines():
        match = TAG.match(line.strip())
        if match is not None:
            tagged.setdefault(match.group("tag"), []).append(json.loads(match.group("json")))
    _WORLD["window"] = {"rc": proc.returncode, "blob": blob, "actions": actions,
                        "menu_rows": menu_rows, "steps": steps, "tips": tips, "lines": tagged}
    return _WORLD["window"]


def one_line(reading, tag):
    found = reading["lines"].get(tag) or []
    if len(found) != 1:
        raise AssertionError("the probe printed %d %r line(s), not one:\n%s"
                             % (len(found), tag, fold(reading["blob"], 2500)))
    return found[0]


def cli_run(*argv):
    proc = subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=clean_environment())
    return proc, (proc.stdout or "") + (proc.stderr or "")


def payload():
    """那个机读出口：算子表（可见性那一格就在它里面）。"""
    if "payload" not in _WORLD:
        proc, blob = cli_run("--api-json")
        if proc.returncode != 0:
            raise AssertionError("mmdm --api-json answered rc=%d: %s" % (proc.returncode, fold(blob)))
        _WORLD["payload"] = json.loads(proc.stdout)
    return _WORLD["payload"]


def entries():
    if "face" not in _WORLD:
        _WORLD["face"] = {str(entry.get("name")): entry for entry in payload()["operators"]}
    return _WORLD["face"]


def help_page(name=None):
    argv = ["--help"] if name is None else ["--help", name]
    key = ("help", name)
    if key not in _WORLD:
        proc, blob = cli_run(*argv)
        _WORLD[key] = {"rc": proc.returncode, "text": proc.stdout or "", "blob": blob}
    return _WORLD[key]


def listed_operators(text):
    """--help 那份清单里的名字（"operators:" 那一段的行首名字）。"""
    lines = (text or "").splitlines()
    heads = [line.strip() for line in lines]
    if "operators:" not in heads:
        raise AssertionError("the help page carries no 'operators:' section: %s" % fold(text))
    names = []
    for line in lines[heads.index("operators:") + 1:]:
        if not line.strip():
            break
        if line.startswith("    "):
            continue
        if line.startswith("  "):
            names.append(line.strip())
            continue
        raise AssertionError("a line of the entry list is neither a name nor a summary: %r" % line)
    return names


def catalog():
    table, _rows, _raw = i18n_catalog.read_catalog()
    return table


def shape_rows():
    if "shape" not in _WORLD:
        if not os.path.isfile(SHAPE_UNIT):
            raise AssertionError("%s was not built: there is no reading of the declaration table (%s)"
                                 % (SHAPE_UNIT, SHAPE_HINT))
        _WORLD["shape"] = instrument.read(SHAPE_UNIT, cwd=ROOT)
    return _WORLD["shape"]


def port_reading():
    """没有窗口的那台宿主：按名调 build_ik_graph，它仍然跑得动。"""
    if "port" in _WORLD:
        return _WORLD["port"]
    with PortOnAHostWithNoWindow("t246-menu-row") as port:
        for operator, params in door(MODEL, MOTION):
            answer = entry_answer(port, operator, params)
            if answer.get("exit_code") != 0:
                raise AssertionError("%s on the host with no window answered rc=%s: %s"
                                     % (operator, answer.get("exit_code"), fold(answer.get("text"))))
        ran = entry_answer(port, OLD_OPERATOR, {})
        graph = entry_answer(port, "ik_graph", {})
    _WORLD["port"] = {"ran": ran, "graph": graph}
    return _WORLD["port"]


def graph_file(name, *argv):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    proc, blob = cli_run(*[piece.replace("@OUT@", path) for piece in argv])
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("that entry wrote no graph (rc=%d): %s" % (proc.returncode, fold(blob)))
    with open(path, "r", encoding="utf-8") as handle:
        text = handle.read()
    indices = sorted({int(match.group(1)) for match in CONSTRAINT_INDEX.finditer(text)})
    reported = CONSTRAINT_COUNT.search(blob)
    return {"path": path, "bytes": text, "indices": indices, "blob": blob,
            "reported": None if reported is None else int(reported.group("constraints"))}


def entry_answer(port, name, params=None, entry="invoke_operator", with_state=False):
    """One module entry named once by the script; the cells below are what that script saw."""
    code = ("try:\n"
            "    result['answer'] = mmdm.%s(%r, **%r)\n"
            "except Exception as exc:\n"
            "    result['error'] = type(exc).__name__\n"
            "    result['exit_code'] = getattr(exc, 'exit_code', 1)\n"
            "    result['text'] = str(exc)\n" % (entry, name, dict(params or {})))
    if with_state:
        code += "result['state'] = mmdm.invoke_operator('state')['data']\n"
    seen = (run_code(port.port, "import mmdm\n" + code) or {}).get("result") or {}
    if "answer" in seen:
        log = seen["answer"].get("log") or []
        return {"ok": True, "exit_code": 0, "refused": False, "log": log,
                "text": "\n".join(str(line) for line in log), "data": seen["answer"].get("data"),
                "state": seen.get("state") or {}}
    return {"ok": False, "exit_code": seen.get("exit_code"), "refused": seen.get("exit_code") == 2,
            "error": seen.get("error"), "log": [], "text": str(seen.get("text") or ""),
            "state": seen.get("state") or {}}



class TheMenuRowBuildsControllersTest(unittest.TestCase):
    """一、菜单那一行：Edit 里那一行、显示 z 目录那一列、按一下落成 build_controllers。"""

    @classmethod
    def setUpClass(cls):
        cls.reading = window_reading()

    def test_the_edit_menu_carries_exactly_one_row_named_for_the_controllers(self):
        self.assertEqual(self.reading["rc"], 0,
                         "the window run is not green (rc=%d): %s" % (self.reading["rc"],
                                                                      fold(self.reading["blob"], 2500)))
        self.assertIn(ACTION, self.reading["actions"],
                      "the window reports no menu row named %s (its own rows are: %s)"
                      % (ACTION, ", ".join(sorted(self.reading["actions"]))))
        row = self.reading["actions"][ACTION]
        self.assertEqual(row["objectName"], ACTION, "that row's objectName differs from the stable name: %r" % (row,))
        self.assertEqual(row["menu"], MENU, "that row is not in the Edit menu: %r" % (row,))
        self.assertEqual(row["command"], OPERATOR, "that row does not land on %s: %r" % (OPERATOR, row))
        self.assertEqual(row["label"], NEW_LABEL_ZH,
                         "that row is not shown as %r: %r" % (NEW_LABEL_ZH, row))
        self.assertEqual(self.reading["menu_rows"][ACTION]["target"], OPERATOR,
                         "the live menu row lands on %r and not on %s: %r"
                         % (self.reading["menu_rows"][ACTION]["target"], OPERATOR,
                            self.reading["menu_rows"][ACTION]))

    def test_pressing_it_once_lands_on_the_controller_builder(self):
        step = self.reading["steps"].get("trigger_action action=" + ACTION)
        self.assertIsNotNone(step, "the script's press left no [STEP] line behind:\n%s"
                             % fold(self.reading["blob"], 2500))
        self.assertEqual((step["ok"], step["status"]), ("1", "ok"),
                         "pressing the menu row did not conclude green: %r" % (step,))
        self.assertEqual(step["command"], OPERATOR,
                         "pressing that row ran %r and not %s: %r" % (step["command"], OPERATOR, step))
        self.assertEqual(step["action"], ACTION, "that step belongs to another action: %r" % (step,))
        landed = one_line(self.reading, "TRIGGER")
        self.assertEqual((landed["ok"], landed["landed"]), (True, OPERATOR),
                         "the answer of that press does not say it landed on %s: %r" % (OPERATOR, landed))
        graph = one_line(self.reading, "GRAPH")
        self.assertEqual(graph["ik_graph_source"], "controller",
                         "after that press the graph's source is %r (this model's arms have no IK, so a graph"
                         " that came from the model would be a different action's work): %r"
                         % (graph["ik_graph_source"], graph))
        self.assertGreater(graph["ik_graph_generated"], 0,
                           "the press landed on %s and yet generated no constraint: %r" % (OPERATOR, graph))


class TheOldNameIsGoneTest(unittest.TestCase):
    """二、旧名不再出现在菜单、可见帮助清单与目录里。"""

    @classmethod
    def setUpClass(cls):
        cls.reading = window_reading()
        cls.listed = listed_operators(help_page()["text"])
        cls.table = catalog()

    def test_the_visible_help_list_no_longer_names_the_derivation(self):
        self.assertNotIn(OLD_OPERATOR, self.listed,
                         "the visible help list still carries %s (the derivation that fills the session is"
                         " internal now): %s" % (OLD_OPERATOR, self.listed))
        self.assertIn(OPERATOR, self.listed,
                      "%s is not in the visible help list, so this criterion cannot tell 'it moved' from"
                      " 'nothing is there': %s" % (OPERATOR, self.listed))

    def test_no_menu_row_and_no_catalog_cell_still_says_the_old_name(self):
        self.assertNotIn(OLD_ACTION, self.reading["actions"],
                         "the window still carries the menu row %s (it was renamed): %s"
                         % (OLD_ACTION, sorted(self.reading["actions"])))
        labels = {row["label"] for row in self.reading["actions"].values()}
        self.assertNotIn(OLD_LABEL_ZH, labels,
                         "a menu row still shows %r: %s" % (OLD_LABEL_ZH, sorted(labels)))
        stale = sorted(key for key, language in self.table
                       if key.rsplit(".", 1)[-1] == OLD_OPERATOR)
        self.assertEqual(stale, [], "the catalog still carries these keys for the retired name: %s" % stale)
        old_values = sorted("%s/%s" % (key, language) for (key, language), value in self.table.items()
                            if OLD_LABEL_ZH in value or OLD_LABEL_EN in value)
        self.assertEqual(old_values, [], "these catalog rows still say the old name: %s" % old_values)


class TheTwoDerivationFacesAreSplitTest(unittest.TestCase):
    """三、两面各走各的：装进会话的那一面内部（不在可见清单与随包文档里，仍按名可调），写盘那一面可见。"""

    @classmethod
    def setUpClass(cls):
        cls.payload = payload()
        cls.face = entries()
        cls.listed = listed_operators(help_page()["text"])

    def test_the_session_filling_face_is_off_every_visible_list(self):
        self.assertIn(OLD_OPERATOR, self.face, "the registry has no %s at all (internal is not deleted)" % OLD_OPERATOR)
        self.assertFalse(self.face[OLD_OPERATOR]["visible"],
                         "%s is still visible in the machine-readable exit: %r"
                         % (OLD_OPERATOR, self.face[OLD_OPERATOR]))
        for surface, listed in (("the visible help list", self.listed),
                                ("the packaged Python API document",
                                 api_doc.visible_operators(self.payload))):
            names = [str(entry.get("name")) for entry in listed] if surface != "the visible help list" else listed
            self.assertNotIn(OLD_OPERATOR, names, "%s still lists %s: %s" % (surface, OLD_OPERATOR, names))
            self.assertIn(OPERATOR, names, "%s does not list %s, so 'it left' and 'the list is empty' look"
                                           " alike here: %s" % (surface, OPERATOR, names))
        document = api_doc.api_doc_text(self.payload)
        heading = api_doc.API_DOC_SECTION_PREFIX + OLD_OPERATOR
        self.assertNotIn(heading, document.splitlines(),
                         "the packaged document text still carries the section %r" % heading)
        internal = api_doc_internal.api_doc_internal_text(self.payload)
        self.assertIn(heading, internal.splitlines(),
                      "the internal list does not carry %r: 'internal' would then mean 'gone'" % heading)

    def test_it_still_runs_when_a_script_names_it(self):
        reading = port_reading()
        ran = reading["ran"]
        self.assertEqual(ran.get("exit_code"), 0,
                         "a script that names %s is still refused (internal is not deleted): %s"
                         % (OLD_OPERATOR, fold(ran.get("text"))))
        graph = reading["graph"].get("data") or {}
        self.assertEqual(graph.get("ik_graph_source"), "model",
                         "naming %s did not fill the session with a graph derived from the model: %r"
                         % (OLD_OPERATOR, graph))
        self.assertGreater(graph.get("ik_graph_derived", 0), 0,
                           "the derivation reported no constraint from the model's own IK: %r" % (graph,))

    def test_the_graph_file_face_stays_visible(self):
        self.assertTrue(self.face["ik_graph_from_model"]["visible"],
                        "ik_graph_from_model left the visible face (it is the only entry that writes a whole"
                        " graph file): %r" % (self.face["ik_graph_from_model"],))
        self.assertIn("ik_graph_from_model", self.listed,
                      "ik_graph_from_model is not in the visible help list: %s" % self.listed)


class TheForceSwitchSaysWhatItCostsTest(unittest.TestCase):
    """四、force 的说明按「会丢掉用户改过的图」重写；接管账那个理由不再出现在任何说明里。"""

    @classmethod
    def setUpClass(cls):
        cls.payload = payload()
        cls.face = entries()

    def force_cell(self, payload_face):
        return [param for param in payload_face[OLD_OPERATOR].get("params") or []
                if param.get("name") == "force"]

    def reason_problems(self, payload_face):
        problems = []
        cells = self.force_cell(payload_face)
        if len(cells) != 1:
            return ["the declaration of %s carries %d '--force' cell(s), not one: this criterion would judge"
                    " nothing" % (OLD_OPERATOR, len(cells))]
        help_text = str(cells[0].get("help") or "")
        summary = str(payload_face[OLD_OPERATOR].get("summary") or "")
        if "user has changed" not in help_text or "graph" not in help_text:
            problems.append("%s --force: the help does not say the reason is the graph the user changed (%r)"
                            % (OLD_OPERATOR, help_text))
        for where, text in (("--force", help_text), ("its summary", summary)):
            for word in ACCOUNT_REASON:
                if word in text.lower():
                    problems.append("%s %s still gives the retired reason %r: %r"
                                    % (OLD_OPERATOR, where, word, text))
        return problems

    def test_the_force_cell_names_the_changed_graph(self):
        self.assertEqual(self.reason_problems(self.face), [], "\n".join(self.reason_problems(self.face)))
        page = help_page(OLD_OPERATOR)
        self.assertEqual(page["rc"], 0, "the page of %s is not green: %s" % (OLD_OPERATOR, fold(page["blob"])))
        self.assertIn("user has changed", page["text"],
                      "the rendered page of %s does not carry the new reason: %s"
                      % (OLD_OPERATOR, fold(page["text"])))

    def test_no_declaration_and_no_tip_still_gives_the_account_reason(self):
        problems = []
        described = 0
        for name, entry in sorted(self.face.items()):
            texts = [str(entry.get("summary") or "")]
            texts += [str(param.get("help") or "") for param in entry.get("params") or []]
            for text in texts:
                described += 1
                for word in ACCOUNT_REASON:
                    if word in text.lower():
                        problems.append("%s: this declaration still says %r: %r" % (name, word, text))
        self.assertGreater(described, len(self.face), "the exit reported no parameter text at all => vacuous")
        tips = window_reading()["tips"]
        self.assertGreater(len(tips), 5, "the window rendered %d status tip(s): the tip surface is empty here"
                           % len(tips))
        for name, text in sorted(tips.items()):
            for word in ACCOUNT_REASON:
                if word in text:
                    problems.append("%s: its status tip still says %r: %r" % (name, word, text))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertIn(OPERATOR, [name[len("mmdm_action_"):] for name in tips],
                      "the status tips carry no row for %s (its copy is missing): %s"
                      % (OPERATOR, sorted(tips)))
        self.assertIn("控制器", tips[ACTION],
                      "the status tip of that row does not talk about controllers: %r" % tips[ACTION])

    def test_the_old_sentence_reds(self):
        doctored = json.loads(json.dumps(self.payload))
        for entry in doctored["operators"]:
            if entry["name"] != OLD_OPERATOR:
                continue
            for param in entry["params"]:
                if param["name"] == "force":
                    param["help"] = ("on = drop the takeover account as part of this action (that is the only"
                                     " reason it is refused), off = the default")
        problems = self.reason_problems({str(entry["name"]): entry for entry in doctored["operators"]})
        self.assertTrue(problems, "a declaration that gives the retired reason went green => this criterion is vacuous")
        self.assertTrue(any("takeover account" in problem for problem in problems),
                        "the counter-proof went red on something else: %s" % problems)


class TheWholeGraphFileComesFromOneEntryTest(unittest.TestCase):
    """五、一份完整的图文件只有一个命名入口：派生那条一次写全，快照那条一次一条。"""

    @classmethod
    def setUpClass(cls):
        cls.face = entries()
        proc, blob = cli_run("inspect", "--model", MODEL, "--format", "json")
        if proc.returncode != 0:
            raise AssertionError("inspect refused this model (rc=%d): %s" % (proc.returncode, fold(blob)))
        bones = json.loads(proc.stdout)["models"][0]["bones"]
        cls.model_ik = len([bone for bone in bones if (bone.get("ik") or {}).get("enabled")])
        cls.whole = graph_file("whole.ikgraph", "ik_graph_from_model", "--model", MODEL, "--bindings", "@OUT@")
        cls.one = graph_file("one.ikgraph", "fk_to_ik", "--model", MODEL, "--chain", "左足,左ひざ",
                             "--end", "左足首", "--bindings", "@OUT@")

    def test_both_graph_entries_are_visible_and_take_a_bindings_cell(self):
        #   这一对入口是票面点名的那两条路（一条写整份图、一条一次写一条约束）；两条都必须在可见面上，
        #   否则"唯一能写出整份图的那个名字"会是一个用户调不到的名字。
        for name in GRAPH_WRITERS:
            self.assertIn(name, self.face, "the registry has no %s at all" % name)
            self.assertTrue(self.face[name]["visible"], "%s left the visible face: %r"
                            % (name, self.face[name]))
            bindings = [param for param in self.face[name].get("params") or []
                        if param.get("name") == "bindings"]
            self.assertEqual(len(bindings), 1,
                             "%s does not declare exactly one --bindings cell (that is where its graph goes): %r"
                             % (name, bindings))
        self.assertNotEqual(WHOLE_GRAPH_ENTRY, SNAPSHOT_ENTRY,
                            "the two routes are one name, so 'only one of them writes the whole graph' would be a"
                            " sentence about one entry")

    def test_the_derivation_writes_every_constraint_the_model_declares_in_one_call(self):
        self.assertGreaterEqual(self.model_ik, LEAST_MODEL_IK,
                                "this model declares %d enabled IK, so 'a whole graph' and 'one constraint'"
                                " look alike: this criterion would spin on nothing" % self.model_ik)
        self.assertEqual(self.whole["reported"], self.model_ik,
                         "ik_graph_from_model says it wrote %r constraint(s) and the model declares %d: %s"
                         % (self.whole["reported"], self.model_ik, fold(self.whole["blob"])))
        self.assertEqual(self.whole["indices"], list(range(self.model_ik)),
                         "the graph file it wrote carries the constraint indices %r (expected 0..%d): %s"
                         % (self.whole["indices"], self.model_ik - 1, self.whole["path"]))

    def test_the_snapshot_entry_writes_one_constraint_per_call(self):
        self.assertEqual(self.one["reported"], 1,
                         "fk_to_ik says it wrote %r constraint(s) for one chain (expected exactly one): %s"
                         % (self.one["reported"], fold(self.one["blob"])))
        self.assertEqual(self.one["indices"], [0],
                         "the graph file of one chain carries the constraint indices %r (expected [0]): %s"
                         % (self.one["indices"], self.one["path"]))
        self.assertLess(self.one["reported"], self.whole["reported"],
                        "the two entries wrote the same number of constraints (%r and %r), so 'a whole graph' is"
                        " not what separates them" % (self.one["reported"], self.whole["reported"]))


class TheVisibilityCellHasOneReaderTest(unittest.TestCase):
    """六、声明那一格可见性就是注册表报的那一格：逐行对账，两份来源一漂就红。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = shape_rows().session_decls()
        cls.face = entries()

    def unread_cell_problems(self, rows, face):
        """声明成 internal 的行不许在可见面上露面 —— 那正是"这一格没人读"的形状。

        反方向（声明 visible、注册表 internal）不判：同名的两半里另一半自己可以声明 internal，合成规则
        是"有一半 internal 整条就 internal"（dump_bones 就是这样），那一向不说明这一格被谁读过。
        """
        problems = []
        judged = 0
        for row in rows:
            if row["face"] == "-" or row["visibility"] != "internal":
                continue
            judged += 1
            declared = row["visibility"] == "visible"
            reported = bool((face.get(row["name"]) or {}).get("visible"))
            if reported and not declared:
                problems.append("%s: its declaration says %s and the registry reports visible=%s (the operator"
                                " face does not carry what the declaration says: some other place decided it)"
                                % (row["name"], row["visibility"], reported))
        if judged == 0:
            problems.append("not one declaration says internal: this criterion would judge nothing")
        return problems

    def test_a_declaration_that_says_internal_is_never_reported_visible(self):
        problems = self.unread_cell_problems(self.rows, self.face)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_registry_carries_the_derivation_as_internal_and_the_two_faces_apart(self):
        declared = {row["name"]: row["visibility"] for row in self.rows}
        self.assertEqual(declared.get(OLD_OPERATOR), "internal",
                         "%s is declared %r (the face that fills the session is internal)"
                         % (OLD_OPERATOR, declared.get(OLD_OPERATOR)))
        self.assertFalse(bool(self.face[OLD_OPERATOR]["visible"]),
                         "the registry still reports %s as visible: %r" % (OLD_OPERATOR, self.face[OLD_OPERATOR]))
        self.assertEqual(sorted(name for name, value in declared.items() if value == "internal"), list(INTERNAL),
                         "the declarations that say internal are %r (expected %r: the session-filling face and the"
                         " two cancels the window's own controls run)"
                         % (sorted(name for name, value in declared.items() if value == "internal"), list(INTERNAL)))
        for name in STILL_VISIBLE:
            self.assertEqual(declared.get(name), "visible",
                             "%s is declared %r: the visibility cell must not sweep the rows tickets 04/05/07"
                             " made visible back into the internal half" % (name, declared.get(name)))
            self.assertTrue(bool(self.face[name]["visible"]), "the registry reports %s as internal" % name)
        self.assertTrue(bool(self.face[WHOLE_GRAPH_ENTRY]["visible"]),
                        "%s (the face that writes a whole graph file) is not visible: %r"
                        % (WHOLE_GRAPH_ENTRY, self.face[WHOLE_GRAPH_ENTRY]))

    def test_a_cell_nobody_reads_reds(self):
        flipped = [dict(row) for row in self.rows]
        victim = next(row for row in flipped if row["name"] == OPERATOR)
        victim["visibility"] = "internal"
        problems = self.unread_cell_problems(flipped, self.face)
        self.assertTrue(problems, "a declaration that says internal while the registry still reports the entry"
                                  " visible went green => this criterion is vacuous")
        self.assertIn(OPERATOR, " ".join(problems),
                      "the counter-proof did not name the row it flipped: %s" % problems)


class TheCopyChangedOnBothSidesTest(unittest.TestCase):
    """七、中英两份文案都换了，没有残留的旧串（含 README 那一句）。"""

    @classmethod
    def setUpClass(cls):
        cls.table = catalog()

    def cell(self, key, language):
        return self.table.get((key, language))

    def test_each_renamed_key_has_both_languages(self):
        for key in ("action." + OPERATOR, "action_tip." + OPERATOR,
                    "readme.walkthrough.note." + OPERATOR):
            with self.subTest(key=key):
                english = self.cell(key, "en")
                chinese = self.cell(key, "zh")
                self.assertTrue(english, "the catalog carries no English row for %s" % key)
                self.assertTrue(chinese, "the catalog carries no Chinese row for %s (that language would fall"
                                         " back to English)" % key)
                self.assertNotEqual(english, chinese, "%s has the same text in both languages" % key)
        self.assertEqual(self.cell("action." + OPERATOR, "zh"), NEW_LABEL_ZH,
                         "the menu label of that row is not %r: %r"
                         % (NEW_LABEL_ZH, self.cell("action." + OPERATOR, "zh")))
        self.assertEqual(self.cell("action." + OPERATOR, "en"), NEW_LABEL_EN,
                         "the English menu label of that row is not %r: %r"
                         % (NEW_LABEL_EN, self.cell("action." + OPERATOR, "en")))

    def test_no_row_still_points_at_the_old_action(self):
        stale = sorted(key for key, _language in self.table
                       if key.rsplit(".", 1)[-1] == OLD_OPERATOR)
        self.assertEqual(stale, [], "these catalog keys still carry the retired action's name: %s" % stale)
        old = sorted("%s/%s" % (key, language) for (key, language), value in self.table.items()
                     if OLD_LABEL_ZH in value or OLD_LABEL_EN in value)
        self.assertEqual(old, [], "these catalog rows still say the old menu name: %s" % old)


if __name__ == "__main__":
    unittest.main(verbosity=2)
