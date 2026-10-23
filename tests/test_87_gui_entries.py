#!/usr/bin/env python3
"""窗口入口表。

票 09 削过：原来 51 条判十来件事，重复的形状有三处——「渲染出来的参数表 == 声明」（同一句判法在三条
用例里各写一遍，加上四条各自的反证）、「可见/内部的那张划分表」（EXPECTED_VISIBILITY 冻结了今天每个
入口的可见性：产品新增一个可见入口就红，红的时候却说不出产品坏在哪）、以及「协议注入动词不许出现在
帮助页里」（那是一份关键词禁令，判的是今天这份散文的用词）。一次性验收也一并删了：默认值 1280x800、
"需要真窗口的参数表"（那是判据自己的样本材料）、以及"内部入口那一段帮助与 --op 的退役拼写"（后者在
test_59 判一次）。
今天留十条：入口表 == 声明的可见集（内部入口可调但不在表里）、参数表两向一致且两段式帮助渲染同一页、
没声明的名字被具名拒绝、声明的名字都被收下、每个入口按它自己声明的全部参数真跑得通、要真窗口的那两个
无头下判否且不留产物、新旧拼写是同一份实现、两个程序报同一个版本、第一段帮助里的全局旗子真的被收下、
以及"短读数要说成这一趟没读全"（器械那一半，防它把缺一条读成产品没渲染）。

票 05 削过：原来这里钉的是1 条英文句子断言（例如「the old verb dialect is gone」），2 条整条用例（只判一句拼法或标题）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_28_gui_screenshot import png_ihdr  # noqa: E402
from test_59_window_wiring import run_raw as run_gui  # noqa: E402
from run_all import block  # noqa: E402

import instrument_self_report  # noqa: E402
import tmp_root

# 这几个名字本模块不直接用，是 test_88 / test_89 从这一层拿的，所以在这里再导出一次。
from gui_entries_support import (  # noqa: E402
    PARAM_ROW, PARAMS_HEADING, block_after, declared_flags, fold, listed_entries, read_declaration,
    rendered_params, report_reading)
from api_json_support import ENTRIES_CLOSING_NOTE  # noqa: E402
from api_json_support import ENTRIES_HEADING  # noqa: E402
from api_json_support import FedReading  # noqa: E402
from api_json_support import SHORT_READING_MARK  # noqa: E402
from api_json_support import ShortReading  # noqa: E402
from api_json_support import entry_listing_text, entry_page_text  # noqa: E402
from api_json_support import entry_reading, listing_reading  # noqa: E402
from api_json_support import require_well_formed, short_reading_report  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("t87-gui-entries")
#: 帮助页里那一行"这里开始一个长名字"的形状（只读产品打印的文本）
ENTRY_LINE = re.compile(r"^[ \t]+(?P<name>--[a-z][a-z0-9-]*)\b")
QT_LINE = re.compile(r"^Qt: build (?P<build>\S+) / runtime (?P<runtime>\S+)$")
WINDOW_FACT = re.compile(r"window=(?P<w>\d+)x(?P<h>\d+)")
KEY_WIDGET_FACT = re.compile(r"key widgets=(?P<found>\d+)/(?P<total>\d+)")
VERSION_FACT = re.compile(r"^(?:mmdm_gui |\[INFO\] MikuMikuDream )(?P<version>\S+)")

# 每个吃值的参数都要配一个能跑通的样本值，漏配那条判定会点名；开关型不吃值。
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
# 样本值取带 IK 的那份夹具：时间轴的约束图必须与模型同族，单关节摆推不出约束。
IK_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
IK_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
SAMPLE_VALUES = {
    "op": "trigger:mmdm_action_new_project",
    "script": os.path.join(TMP, "declared-script.py"),
    "output": "declared-output.png",
    "shot": "declared-shot.png",
    "size": "320x240",
# profile 取 stable（窗口默认）：--profile none 加 --substeps 是点名拒绝，样本值不能把它变成拒绝臂。
    "profile": "stable",
    "camera": IK_MOTION,
    "instances": "1:t=12,0,0",
    "viewport-size": "1280x800",
    "print-vertices": "1",
    "backend": "d3d11",
    "model": IK_MODEL,
    "motion": IK_MOTION,
    "substeps": "2",
    "start": "0",
    "end": "2",
    "frame": "0",
    "ik-graph": os.path.join(TMP, "declared-graph.ikgraph"),
    "camera-aspect": "1.6",
    "preview": "export",
    "scrub": "0",
    "radius": "0.5",
    "shot-before": "declared-shot-before.png",
}

ENTRY_SAMPLE_OVERRIDES = {
    # 唯一的那条输入只收文件（票 07）：样本值得是一个真在盘上的脚本，否则那一次跑在入口自己的
    # 参数那一步就拒了，量到的就不是"声明的全部参数真的跑得通"。
    "python": {"script": os.path.join(ROOT, "tests", "blender", "empty_session_probe.py")},
    "gizmo_probe": {"op": "select:1"},
    "gizmo_window": {"op": "select:1"},
}

NOT_TOGETHER_WITH = {
    "project-load": "工程装载与会话来源其余参数互斥：这两个来源必然漂（那条判决由它自己那条判据单判）",
}

# viewport_render 要真窗口：offscreen 下拿不到 RHI，它必须判否 rc=1，不是拒绝 rc=2。
EXPECTED_RUN_EXIT = {
    "viewport_render": 1,
    "gizmo_window": 1,
}

NEEDS_A_REAL_WINDOW = {"python": ("shot",)}

INVENTED = ("no_such_parameter", "another-one")

CONTROL_GLOBAL = "--zz-no-such-flag-control-9f2a"
CONTROL_GLOBAL_NAME = CONTROL_GLOBAL.lstrip("-")
CONTROL_PARAM = "zz-no-such-parameter-control-9f2a"
PLACEHOLDER = "<the name under test>"

REFUSAL_EXIT = 2

NO_PARAMETER = re.compile(r"has no parameter (?P<name>--[a-z][a-z0-9-]*)")
DECLARES_CLAUSE = re.compile(r"it declares: (?P<names>[^;]*)")
DECLARES_NOTHING = "it declares no parameters"

_HELP_RENDERS = {}
GLOBAL_CACHE = {}
PROBE_CACHE = {}


def help_render(entry=None):
    if entry not in _HELP_RENDERS:
        _HELP_RENDERS[entry] = run_gui("--help") if entry is None else run_gui("--help", entry)
    return _HELP_RENDERS[entry]


def declared_params_of(entry):
    for name, _visibility, params in read_declaration():
        if name == entry:
            return params
    return []


def stage_text(entry=None):
    proc = help_render(entry)
    if entry is None:
        return entry_listing_text(proc)
    return entry_page_text(proc, entry, declared_params_of(entry))


def both_stages(declared):
    return stage_text(None), {name: stage_text(name) for name, _visibility, _params in declared}


def text_of(proc):
    return fold((proc.stdout or "") + (proc.stderr or ""))


def normalise(text, name):
    return (text or "").replace("--" + name, PLACEHOLDER).replace(name, PLACEHOLDER)


def set_problems(wanted, got, what):
    missing = sorted(set(wanted) - set(got))
    extra = sorted(set(got) - set(wanted))
    problems = []
    if missing:
        problems.append("%s: declared but not rendered: %s" % (what, missing))
    if extra:
        problems.append("%s: rendered but not declared: %s" % (what, extra))
    return problems


def line_head_names(text):
    found = {}
    for number, line in enumerate((text or "").split("\n"), 1):
        match = ENTRY_LINE.match(line)
        if match:
            found.setdefault(match.group("name"), []).append(number)
    return found


def table_problems(declared, stages):
    problems = []
    for name, _visibility, params in declared:
        if name not in stages:
            problems.append("the entry %r has no second stage rendered: this criterion cannot judge its "
                            "parameter table at all" % name)
            continue
        printed = {head.lstrip("-") for head in line_head_names(stages[name])}
        for extra in sorted(printed - set(params)):
            problems.append("the parameter table of the entry %r prints --%s, and no declaration gives that"
                            " entry that name: the help says something the binary does not have"
                            % (name, extra))
        for missing in sorted(set(params) - printed):
            problems.append("the entry %r declares --%s and its help starts no line with it: the rendering"
                            " did not keep up with the declaration" % (name, missing))
    return problems


def starts_with(line, name):
    match = ENTRY_LINE.match(line)
    return match is not None and match.group("name") == name


def global_flag_taken(name):
    if name in GLOBAL_CACHE:
        return GLOBAL_CACHE[name]
    probe = run_gui(*(["--" + name] * 3))
    control = run_gui(*([CONTROL_GLOBAL] * 3))
    left = (probe.returncode, fold(probe.stdout), normalise(probe.stderr, name))
    right = (control.returncode, fold(control.stdout), normalise(control.stderr, CONTROL_GLOBAL_NAME))
    GLOBAL_CACHE[name] = left != right
    return GLOBAL_CACHE[name]


def global_flag_note(name):
    probe = run_gui(*(["--" + name] * 3))
    control = run_gui(*([CONTROL_GLOBAL] * 3))
    return ("--%s -> rc=%d %r ; control %s -> rc=%d %r"
            % (name, probe.returncode, fold(probe.stderr)[:220],
               CONTROL_GLOBAL, control.returncode, fold(control.stderr)[:220]))


def probe_argv(entry, params):
    return [entry] + ["--%s=1" % param for param in params] + ["--%s=1" % CONTROL_PARAM]


def probe_reading(entry, params):
    if entry not in PROBE_CACHE:
        argv = probe_argv(entry, params)
        PROBE_CACHE[entry] = (argv, run_gui(*argv))
    return PROBE_CACHE[entry]


def says_it_declares(blob):
    match = DECLARES_CLAUSE.search(blob)
    if match is not None:
        return [item.strip().lstrip("-") for item in match.group("names").split(",") if item.strip()]
    if DECLARES_NOTHING in blob:
        return []
    return None


def taken_problems(entry, params, argv, proc):
    command = " ".join(argv)
    blob = fold((proc.stdout or "") + (proc.stderr or ""))
    problems = []
    if proc.returncode != REFUSAL_EXIT:
        problems.append("%s: rc=%d, and a parse-time refusal is %d (%s)"
                        % (command, proc.returncode, REFUSAL_EXIT, blob))
    if proc.stdout:
        problems.append("%s: a refusal did nothing at all, yet stdout carries text: %s"
                        % (command, fold(proc.stdout)))
    stopped = NO_PARAMETER.search(proc.stderr or "")
    if stopped is None:
        problems.append("%s: the refusal names no parameter, so nothing here says which name it stopped"
                        " at (%s)" % (command, blob))
    elif stopped.group("name").lstrip("-") != CONTROL_PARAM:
        problems.append("the entry %r does not take --%s, which the declaration table gives it: %s"
                        % (entry, stopped.group("name").lstrip("-"), blob))
    said = says_it_declares(proc.stderr or "")
    if said is None:
        problems.append("%s: this run cannot read the binary's own declared set of parameters out of that"
                        " refusal, so the two declarations cannot be reconciled (this arm lost its"
                        " material; it is not a verdict about any wording): %s" % (command, blob))
    else:
        problems += set_problems(params, said, "the names the binary says the entry %r declares" % entry)
    return problems


def sample_material_problems(declared, samples, excluded, flags):
    wanted = {param for _name, _visibility, params in declared for param in params}
    problems = ["%s: no sample value, and no reason written why it is not given" % param
                for param in sorted(wanted - set(samples) - set(excluded) - set(flags))]
    problems += ["%s: nobody declares this sample value / mutual-exclusion note any more (either delete it,"
                 " or write why it is still there)" % param
                 for param in sorted((set(samples) | set(excluded)) - wanted)]
    problems += ["%s: the mutual-exclusion note has no reason" % param for param in sorted(excluded)
                 if not excluded[param].strip()]
    problems += ["%s: the declaration says it takes no value, and no entry declares it any more" % param
                 for param in sorted(set(flags) - wanted)]
    return problems


def same_run_problem(left, right, left_name, right_name):
    if left.returncode != right.returncode:
        return "the exit code of %s is %d, the one of %s is %d" % (left_name, left.returncode, right_name,
                                               right.returncode)
    if left.stdout == right.stdout and left.stderr == right.stderr:
        return None
    expected = (left.stdout or "").split("\n")
    actual = (right.stdout or "").split("\n")
    for number in range(max(len(expected), len(actual))):
        first = expected[number] if number < len(expected) else "<no such line>"
        second = actual[number] if number < len(actual) else "<no such line>"
        if first != second:
            return ("the output of %s and of %s is not the same: it drifts from line %d on -- %r vs %r"
                    % (left_name, right_name, number + 1, first[:200], second[:200]))
    return ("the stdout of %s and of %s is word for word identical but the stderr differs"
            " (stdout %d / %d bytes)"
            % (left_name, right_name, len(left.stdout or ""), len(right.stdout or "")))


def tmp_path(*parts):
    return os.path.join(TMP, *parts)


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


PRODUCT_PARAMETERS = ("output", "shot", "shot-before")

# 四块各起一个进程并行跑：吃文件的样本值按用例 tag 各取一份，保证产物路径不相交。
FILE_SAMPLE_PARAMS = ("script", "ik-graph")

_DERIVED_GRAPHS = set()


def sample_value(param, tag):
    value = SAMPLE_VALUES[param]
    if param not in FILE_SAMPLE_PARAMS:
        return value
    return tmp_path("%s-%s" % (tag, os.path.basename(value)))


def run_entry_with_declared(name, params, product, tag):
    skip = set(NEEDS_A_REAL_WINDOW.get(name, ()))
    flags = declared_flags()
    if "ik-graph" in params:
        derived_graph_for(tag)
    argv = [name]
    for param in params:
        if param in skip or param in NOT_TOGETHER_WITH:
            continue
        if param in flags:
            argv.append("--" + param)
            continue
        overrides = ENTRY_SAMPLE_OVERRIDES.get(name, {})
        if param in overrides:
            value = overrides[param]
        elif param in PRODUCT_PARAMETERS:
            value = product
        elif param in FILE_SAMPLE_PARAMS:
            value = sample_value(param, tag)
        else:
            value = SAMPLE_VALUES[param]
        argv += ["--" + param, value]
    return run_gui(*argv)


def refusal_problems(name, product, argv, proc):
    blob = fold((proc.stdout or "") + (proc.stderr or ""))
    problems = []
    if proc.returncode != REFUSAL_EXIT:
        problems.append("%r was not refused (rc=%d, and a refusal is %d): %s"
                        % (name, proc.returncode, REFUSAL_EXIT, blob))
    if name not in blob:
        problems.append("%r was refused without naming it (a refusal has to say which parameter it would"
                        " have ignored): %s" % (name, blob))
    if proc.stdout:
        problems.append("%r was refused, yet stdout carries text (a refusal does nothing at all): %s"
                        % (name, fold(proc.stdout)))
    if os.path.exists(product):
        problems.append("%r was refused, yet the product %s landed on disk" % (name, product))
    return problems


def undeclared_probe(entry, params, name, product=None):
    if product is None:
        product = tmp_path("refused-%s-%s.png" % (entry, name.replace("/", "_")))
    rm(product)
    argv = [entry, "--" + name, "1"]
    if "output" in params:
        argv += ["--output", product]
    return name, product, argv, run_gui(*argv)


def borrowed_probe(declared, entry, index):
    every = sorted({param for _name, _visibility, params in declared for param in params})
    own = set()
    for name, _visibility, params in declared:
        if name == entry:
            own = set(params)
    candidates = [param for param in every if param not in own]
    if not candidates:
        raise AssertionError("the entry %r declares every name the table and the legacy spellings name:"
                             " there is nothing to borrow for this arm" % entry)
    return candidates[index % len(candidates)]


def doctored(proc, returncode=None, stdout=None, stderr=None):
    return subprocess.CompletedProcess(
        list(getattr(proc, "args", ()) or ()),
        proc.returncode if returncode is None else returncode,
        proc.stdout if stdout is None else stdout,
        proc.stderr if stderr is None else stderr)


def declared_params(name, declared=None):
    for entry, _visibility, params in (declared if declared is not None else read_declaration()):
        if entry == name:
            return params
    return []


def flipped_declaration_reading(name):
    """把器械自报的那一行 takes_value 翻过来的一份读数：判据读的就是那一格，不是它自己的样本。"""
    lines = []
    flipped = 0
    for line in report_reading().text.splitlines():
        row = instrument_self_report.row_of(line) if line.strip() else None
        if row is not None and row["tag"] == instrument_self_report.TAG_ENTRY_PARAM and row["name"] == name:
            was = "0" if row["takes_value"] == 1 else "1"
            line = re.sub(r"takes_value=[01]", "takes_value=" + was, line)
            flipped += 1
        lines.append(line)
    if not flipped:
        raise AssertionError("the instrument prints no parameter row for %r: this arm lost its material" % name)
    return instrument_self_report.parse("\n".join(lines) + "\n")


def derived_graph(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rm(path)
    proc = subprocess.run([MMDM, "ik_graph_from_model", "--model", IK_MODEL,
                           "--bindings", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("cannot produce that constraint graph (rc=%d): %s" % (proc.returncode, text_of(proc)))
    return path


def derived_graph_for(tag):
    path = sample_value("ik-graph", tag)
    if path not in _DERIVED_GRAPHS:
        derived_graph(path)
        _DERIVED_GRAPHS.add(path)
    return path


def setUpModule():
    os.makedirs(TMP, exist_ok=True)


def verbatim_version(stdout):
    for line in (stdout or "").splitlines():
        match = VERSION_FACT.match(line.strip())
        if match is not None:
            return match.group("version")
    return None


class TheEntryListIsTheDeclaredVisibleSetTest(unittest.TestCase):
    """入口表 == 声明里的可见集（两向），内部入口可调但不在表里，而且每个列出来的入口都渲染得出自己的页。
    反证在同一条用例里：往声明里加一个假入口、或从表里拿掉一个，判定必须红并点名它。"""

    @classmethod
    def setUpClass(cls):
        cls.help = help_render()
        cls.text = stage_text(None)
        cls.declared = read_declaration()
        cls.listed = listed_entries(cls.text)

    def visible_set(self, declared):
        return {name for name, visibility, _params in declared if visibility == "Visible"}

    def test_the_list_is_exactly_the_declared_visible_set_and_the_internal_ones_stay_callable(self):
        self.assertEqual(self.help.returncode, 0, text_of(self.help))
        problems = set_problems(self.visible_set(self.declared), set(self.listed),
                                "the entry list (every visible entry has to be in it, no internal entry may be)")
        self.assertEqual(problems, [], "%s" % problems)
        internal = [name for name, visibility, _params in self.declared if visibility == "Internal"]
        self.assertTrue(internal,
                        "the declaration table holds not one internal entry: this criterion cannot judge that the"
                        " internal entries are still callable")
        self.assertEqual([name for name in internal if name in self.listed], [],
                         "an internal entry appears in the --help list (its one meaning is not to be in the list)")
        for name in sorted(self.listed):
            proc = help_render(name)
            self.assertEqual(proc.returncode, 0,
                             "the entry %r in the list cannot even render its --help: %s" % (name, text_of(proc)))

        #   反证：声明里多一个真实的目录里没有的入口，或表里少一行，这条判定必须红并点名。
        fake = ("fake_probe", "Visible", ["made_up_param"])
        smuggled = set_problems(self.visible_set(list(self.declared) + [fake]), set(self.listed),
                                "the first-stage list (after adding the fake entry fake_probe)")
        self.assertTrue(smuggled, "after adding the fake entry into the declaration the verdict is still green => it is vacuous")
        self.assertIn("fake_probe", " ".join(smuggled))
        self.assertEqual(run_gui("--help", "fake_probe").returncode, 2,
                         "the second stage of the fake entry rendered after all")
        for victim in sorted(self.listed):
            trimmed = set_problems(self.visible_set(self.declared),
                                   set(name for name in self.listed if name != victim),
                                   "the entry list (after dropping %r)" % victim)
            self.assertTrue(trimmed, "after dropping the entry %r from the list this verdict is still green => it is vacuous" % victim)
            self.assertIn(victim, " ".join(trimmed))


class TheEntryParameterTableIsTwoWayTest(unittest.TestCase):
    """渲染出来的参数表 == 声明给这个入口的那些名字（两向），且两段式帮助（--help <入口> 与 <入口> --help）
    渲染的是同一页。反证在同一条用例里：塞一个没声明的名字进去、或拿掉一个声明过的，判定必须红并点名。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.declared = read_declaration()

    def test_the_rendered_set_equals_the_declared_set_for_every_entry_in_both_spellings(self):
        for name, visibility, params in self.declared:
            with self.subTest(entry=name):
                proc = help_render(name)
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 0, "--help %s must be green: %s" % (name, blob))
                problems = set_problems(params, rendered_params(stage_text(name)),
                                        "the parameter table of the entry %r" % name)
                self.assertEqual(problems, [], "%s (visibility %s)" % (problems, visibility))
                second = run_gui(name, "--help")
                self.assertEqual(second.returncode, 0, text_of(second))
                self.assertEqual(proc.stdout, second.stdout,
                                 "--help %s and %s --help do not render the same table" % (name, name))

        entry, _visibility, params = self.declared[0]
        printed = rendered_params(stage_text(entry))
        self.assertEqual(sorted(set(printed) - set(params)), [],
                         "this counter-proof starts from a non-empty difference => the healthy tree is already red")
        extra = set_problems(params, printed + ["not_declared"],
                             "the parameter table of the entry %r (one rendered too many)" % entry)
        self.assertTrue(extra, "after rendering one more parameter the two-way verdict is still green => it is vacuous")
        self.assertIn("not_declared", " ".join(extra))
        for entry, _visibility, params in self.declared:
            if not params:
                continue
            victim = params[0]
            trimmed = set_problems(params, [item for item in rendered_params(stage_text(entry)) if item != victim],
                                   "the parameter table of the entry %r (after dropping %r)" % (entry, victim))
            self.assertTrue(trimmed, "entry %s: the two-way verdict is still green after dropping %s => it is vacuous"
                            % (entry, victim))
            self.assertIn(victim, " ".join(trimmed))


class TheDeclarationDecidesWhatAnEntryTakesTest(unittest.TestCase):
    """声明的名字都被收下（二进制停在这个名字上），没声明的名字以 rc=2 具名拒绝、stdout 为空、不留产物。
    反证在同一条用例里：把 rc 改 0、把 stdout 塞满、把停下的名字挪到别的名字上，判定都必须红。"""

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()

    def test_each_entry_takes_every_name_it_declares_and_refuses_the_ones_it_does_not(self):
        problems = []
        for entry, _visibility, params in self.declared:
            argv, proc = probe_reading(entry, params)
            problems += taken_problems(entry, params, argv, proc)
        self.assertEqual(problems, [], "\n".join(problems))

        found = [own for name, _visibility, own in self.declared if name == "screenshot"]
        self.assertEqual(len(found), 1, "the entry this counter-evidence is built on is gone from the table")
        entry, params = "screenshot", found[0]
        self.assertGreaterEqual(len(params), 2, "this counter-evidence needs an entry with two declared names")
        argv, proc = probe_reading(entry, params)
        self.assertEqual(taken_problems(entry, params, argv, proc), [],
                         "this counter-evidence starts from a red reading => it has no material")
        ran = taken_problems(entry, params, argv, doctored(proc, returncode=0))
        self.assertTrue(ran, "an entry that exited 0 on a name it does not take went green")
        self.assertIn("rc=0", " ".join(ran))
        chattered = taken_problems(entry, params, argv, doctored(proc, stdout="half a screen of conclusions\n"))
        self.assertTrue(chattered, "a refusal that printed a screen of output went green")
        self.assertIn("stdout", " ".join(chattered))
        stopped = (proc.stderr or "").replace("has no parameter --" + CONTROL_PARAM,
                                              "has no parameter --" + params[0])
        self.assertNotEqual(stopped, proc.stderr, "the refusal subject is not where this arm looks for it")
        wrong = taken_problems(entry, params, argv, doctored(proc, stderr=stopped))
        self.assertTrue(wrong, "after the binary stops at a declared name this verdict is still green => it is vacuous")
        self.assertNotIn(CONTROL_PARAM, " ".join(wrong), "the wrong name went red, not the one that was moved")


class TheUndeclaredNameIsRefusedTest(unittest.TestCase):
    """一个这个入口没声明的名字：rc=2、点名它、stdout 为空、不留产物。每个入口各两个探针（一个借别处
    声明过的名字、一个谁都没声明过的名字）。反证在同一条用例里：四条读数各动一处，判定必须各红一次。"""

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()

    def test_a_name_the_entry_does_not_declare_is_refused_with_its_name(self):
        for index, (name, _visibility, params) in enumerate(self.declared):
            unknown = (borrowed_probe(self.declared, name, index), INVENTED[index % len(INVENTED)])
            for probe in unknown:
                with self.subTest(entry=name, parameter=probe):
                    problems = refusal_problems(*undeclared_probe(name, params, probe))
                    self.assertEqual(problems, [], "%s" % problems)

        entry, _visibility, params = self.declared[0]
        probe = INVENTED[0]
        product = tmp_path("counter-proof-refusal.png")
        name, product, argv, proc = undeclared_probe(entry, params, probe, product)
        self.assertEqual(refusal_problems(name, product, argv, proc), [],
                         "this counter-evidence starts from a red reading => it has no material")
        moved = refusal_problems(name, product, argv, doctored(proc, returncode=0))
        self.assertTrue(moved, "only the exit code moved, so exactly one reading may go red: %s" % moved)
        self.assertIn(name, " ".join(moved))
        anonymous = doctored(proc, stderr="[FAIL] entry '%s' takes --key value arguments, got this one: 1\n" % entry)
        hidden = refusal_problems(name, product, argv, anonymous)
        self.assertTrue(hidden, "only the sentence moved, so exactly one reading may go red: %s" % hidden)
        self.assertIn(name, " ".join(hidden))
        chattered = refusal_problems(name, product, argv, doctored(proc, stdout="half a screen of conclusions\n"))
        self.assertTrue(chattered, "%s" % chattered)
        self.assertIn("stdout", " ".join(chattered))
        try:
            with open(product, "w", encoding="utf-8") as handle:
                handle.write("a product that should not be there\n")
            left = refusal_problems(name, product, argv, proc)
        finally:
            rm(product)
        self.assertTrue(left, "only the product appeared, so exactly one reading may go red: %s" % left)
        self.assertIn(os.path.basename(product), " ".join(left))


class TheDeclaredParametersReallyRunTheEntryTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.declared = read_declaration()

    def test_every_declared_parameter_is_given_a_value_or_is_a_declared_flag(self):
        # 互斥的参数不进样本命令行，但仍要在这里露面，免得「忘了配」与「有意不给」分不出来。
        problems = sample_material_problems(self.declared, SAMPLE_VALUES, NOT_TOGETHER_WITH, declared_flags())
        self.assertEqual(problems, [], "the completeness of the sample values: %s" % problems)
        flags = declared_flags()
        self.assertTrue(flags, "the declaration names no parameter that takes no value: this arm has no material")
        for name in sorted(flags):
            with self.subTest(parameter=name):
                flipped = declared_flags(flipped_declaration_reading(name))
                self.assertNotIn(name, flipped,
                                 "after flipping its takes_value cell the reader still calls %r a flag =>"
                                 " this reading is not the declaration's own" % name)

    def test_the_declared_parameters_really_run_the_entry(self):
        for name, _visibility, params in self.declared:
            if name in EXPECTED_RUN_EXIT:
                continue
            with self.subTest(entry=name):
                os.makedirs(TMP, exist_ok=True)
                tag = "declared-run-%s" % name
                product = tmp_path("%s.png" % tag)
                rm(product)
                proc = run_entry_with_declared(name, params, product, tag)
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 0,
                                 "%r cannot run with the full set of parameters it declares itself (the entries"
                                 " that cannot are the ones in EXPECTED_RUN_EXIT, and they are judged by"
                                 " test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses): %s"
                                 % (name, blob))
                self.assertNotIn("[FAIL]", proc.stdout, blob)
                self.assertTrue(proc.stdout.strip(), "%r ran without saying a single word" % name)

    def test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses(self):
        declared = {name: params for name, _visibility, params in self.declared}
        for name in sorted(EXPECTED_RUN_EXIT):
            with self.subTest(entry=name):
                self.assertIn(name, declared, "the entry %r that needs a real window is not in the declaration table" % name)
                tag = "real-window-%s" % name
                product = tmp_path("%s.png" % tag)
                leftovers = [product, product + ".shot.png", product + ".shot-before.png"]
                for path in leftovers:
                    rm(path)
                proc = run_entry_with_declared(name, declared[name], product, tag)
                blob = text_of(proc)
                self.assertEqual(proc.returncode, EXPECTED_RUN_EXIT[name],
                                 "the exit code of %r headless is not the one it should have: %s" % (name, blob))
                self.assertTrue(blob.strip(), "%r quit without saying a single sentence" % name)
                for path in leftovers:
                    self.assertFalse(os.path.exists(path), "%r left a product behind although it judged no: %s" % (name, path))


class TheOldFormsKeepWorkingTest(unittest.TestCase):
    """一个入口有两条路（新拼写与旧旗子）时，它们必须还是同一份实现：同一个退出码、同一份输出，
    截图那条连 PNG 的字节都一样。反证在同一条用例里：把一臂的输出多加一个字节，判定必须红。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_each_entry_runs_and_the_old_spelling_says_the_same_thing(self):
        for name, old in (("version", ["--version"]),
                          ("self_test", ["--self-test"]),
                          ("smoke_test", ["--smoke-test"])):
            with self.subTest(entry=name):
                new_form = run_gui(name)
                old_form = run_gui(*old)
                problem = same_run_problem(new_form, old_form, "mmdm_gui " + name,
                                           "mmdm_gui " + " ".join(old))
                self.assertIsNone(problem, problem)
                self.assertEqual(new_form.returncode, 0, text_of(new_form))
                self.assertTrue(new_form.stdout.strip(), "%r ran without saying a single word" % name)

        product = tmp_path("same-path.png")
        rm(product)
        new_form = run_gui("screenshot", "--output", product, "--size", "320x240")
        self.assertEqual(new_form.returncode, 0, text_of(new_form))
        self.assertEqual(png_ihdr(product)[:2], (320, 240), text_of(new_form))
        with open(product, "rb") as handle:
            new_bytes = handle.read()
        rm(product)
        old_form = run_gui("--screenshot", product, "--screenshot-size", "320x240")
        self.assertEqual(old_form.returncode, 0, text_of(old_form))
        with open(product, "rb") as handle:
            old_bytes = handle.read()
        problem = same_run_problem(new_form, old_form, "mmdm_gui screenshot", "mmdm_gui --screenshot")
        self.assertIsNone(problem, problem)
        self.assertEqual(new_bytes, old_bytes,
                         "the two spellings produce different PNG bytes => they are not one and the same implementation")

        control = run_gui("version")
        self.assertIsNone(same_run_problem(control, run_gui("--version"), "the new spelling", "the old spelling"),
                          "the control group is red to begin with => this verdict has no resolving power")
        drifted = subprocess.CompletedProcess(control.args, control.returncode,
                                              (control.stdout or "") + "x", control.stderr)
        problem = same_run_problem(drifted, run_gui("--version"), "the new spelling (one byte more)", "the old spelling")
        self.assertIsNotNone(problem, "after the two command lines differ by one byte the criterion is still green => it is vacuous")
        self.assertIn("is not the same", problem)

    def test_the_version_entry_reports_the_facts_the_two_programs_share(self):
        proc = run_gui("version")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        qt = [match.groupdict() for match in
              (QT_LINE.match(line.strip()) for line in proc.stdout.splitlines()) if match]
        self.assertTrue(qt, "the version path did not report the Qt build / runtime: %s" % blob)
        self.assertEqual(qt[0]["build"], qt[0]["runtime"],
                         "the build-time and the run-time Qt are not the same one: %s" % qt[0])
        cli = subprocess.run([MMDM, "version"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", cwd=ROOT)
        self.assertEqual(cli.returncode, 0, text_of(cli))
        self.assertEqual(verbatim_version(proc.stdout), verbatim_version(cli.stdout),
                         "the two programs report different tool versions (that one fact has a single source)")

    def test_a_run_without_reason_is_refused_by_name(self):
        proc = run_gui("no_such_entry")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("no_such_entry", blob, blob)


class TheNamesTheHelpPrintsAreTakenTest(unittest.TestCase):
    """第一段帮助里每一个行首的长名字，二进制都得真的收下；对照组（谁都没声明的名字）必须不被收下，
    否则这条判定没有牙齿。"""

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()
        cls.stage1, cls.stages = both_stages(cls.declared)

    def test_every_global_flag_the_first_stage_prints_is_taken(self):
        self.assertTrue(self.stage1.strip())
        self.assertGreaterEqual(len(self.stages), 8, "only %d entries rendered a second stage" % len(self.stages))
        problems = []
        for name in sorted(line_head_names(self.stage1)):
            if not global_flag_taken(name.lstrip("-")):
                problems.append("the first-stage help starts a line with %s: the binary does not take it -- %s"
                                % (name, global_flag_note(name.lstrip("-"))))
        self.assertEqual(problems, [], "%s" % problems)
        self.assertFalse(global_flag_taken(CONTROL_GLOBAL_NAME),
                         "the control %s reads as \"accepted\" => this criterion has no teeth" % CONTROL_GLOBAL)
        heads = set(line_head_names(self.stage1))
        for text in self.stages.values():
            heads.update(line_head_names(text))
        self.assertGreaterEqual(len(heads), 20,
                                "only %d long names start a line across the two help stages => this criterion cannot see anything" % len(heads))
        self.assertGreaterEqual(len(GLOBAL_CACHE), 2, "only %d names of the first stage were really run" % len(GLOBAL_CACHE))


# 帮助偶发短读不能当成产品没渲染：先过成形检查，不成形就记未判定。
class TheHelpPageProvesItsOwnShapeTest(unittest.TestCase):
    """这一族判的是器械那一半：一份短了的读数要说「这一趟我没读全」，不许说成产品没渲染。
    四条臂：完整读数判得出成形；截在行边界的一页与截掉尾巴的入口表都被记成"这一跑的短读数"；
    同一页去掉成形检查就会被判成产品的措辞（说明这道检查有牙齿）；而一页在**两处**同时少一行的
    （自洽地少）仍是成形的，照样被与声明对账判红。"""

    CUT_ENTRY = "python"

    @classmethod
    def setUpClass(cls):
        cls.declared = {name: params for name, _visibility, params in read_declaration()}
        cls.page_proc = help_render(cls.CUT_ENTRY)
        cls.listing_proc = help_render()
        cls.page = stage_text(cls.CUT_ENTRY)
        cls.listing = stage_text(None)
        print("[T87-reading] the page of %s is %d characters on %d line(s); the listing is %d characters"
              " on %d line(s)"
              % (cls.CUT_ENTRY, len(cls.page), len(cls.page.splitlines()),
                 len(cls.listing), len(cls.listing.splitlines())))

    def declared_of_cut(self):
        return self.declared.get(self.CUT_ENTRY) or []

    def readings(self, page=None, listing=None):
        return [entry_reading(self.CUT_ENTRY,
                              self.page_proc if page is None else FedReading(page),
                              self.declared_of_cut()),
                listing_reading(self.listing_proc if listing is None else FedReading(listing),
                                ENTRIES_HEADING, "mmdm_gui --help", ENTRIES_CLOSING_NOTE)]

    def cut_page(self):
        return "".join((self.page_proc.stdout or "").splitlines(True)[:-1])

    def cut_listing(self):
        return "".join((self.listing_proc.stdout or "").splitlines(True)[:-3])

    def page_without(self, param):
        pattern = re.compile(r"\[?--" + re.escape(param) + r"(?: <value>)?\]?")
        out = []
        for line in self.page.splitlines(True):
            if line.startswith("  --" + param + " "):
                continue
            if line.strip().startswith("mmdm_gui " + self.CUT_ENTRY + " "):
                line = pattern.sub("", line)
            out.append(line)
        return "".join(out)

    def test_a_short_reading_is_named_as_this_runs_reading_and_not_as_the_product(self):
        for label, _proc, problems in self.readings():
            self.assertEqual(problems, [], "%s was judged short although it is the real reading" % label)
        require_well_formed(self.readings())
        self.assertEqual(entry_listing_text(self.listing_proc), self.listing)
        self.assertEqual(entry_page_text(self.page_proc, self.CUT_ENTRY, self.declared_of_cut()), self.page)

        page = self.cut_page()
        self.assertNotEqual(page, self.page, "the cut dropped nothing => this arm spins on nothing")
        with self.assertRaises(ShortReading):
            entry_page_text(FedReading(page), self.CUT_ENTRY, self.declared_of_cut())
        report = short_reading_report(*self.readings(page=page)[0])
        print("[T87-reading] the same page, cut at a line boundary:\n%s" % report)
        self.assertIn(SHORT_READING_MARK, report)
        self.assertIn(self.CUT_ENTRY, report)
        self.assertIn("%d character" % len(page), report)
        self.assertIn(self.declared_of_cut()[-1], report,
                      "the report has to name which row is missing: %s" % report)
        self.assertNotIn("does not render", report,
                         "a short reading must not be told as the product not rendering it: %s" % report)

        listing = self.cut_listing()
        self.assertNotEqual(listing, self.listing, "the cut dropped nothing => this arm spins on nothing")
        with self.assertRaises(ShortReading):
            entry_listing_text(FedReading(listing))
        report = short_reading_report(*self.readings(listing=listing)[1])
        print("[T87-reading] the same listing, cut three lines short:\n%s" % report)
        self.assertIn(SHORT_READING_MARK, report)
        self.assertIn("no summary line below it", report)
        self.assertIn("closing note", report)
        self.assertNotIn("does not render", report)

        #   去掉成形检查，同一页就会被当成产品的措辞：这道检查确实在挡那件事。
        dropped = self.declared_of_cut()[-1]
        problems = set_problems(self.declared_of_cut(), rendered_params(page),
                                "the parameter table of the entry %r" % self.CUT_ENTRY)
        self.assertTrue(problems, "the cut page has to come out as today's wording without the check")
        self.assertIn("declared but not rendered", " ".join(problems))
        self.assertIn(dropped, " ".join(problems))
        self.assertNotIn(SHORT_READING_MARK, " ".join(problems))

        #   一页在参数表与用法摘要两处同时少一行 = 自洽地少：成形检查放它过去，与声明对账照样判红。
        param = self.declared_of_cut()[-1]
        consistent = self.page_without(param)
        self.assertNotEqual(consistent, self.page, "this sample shows no change => the arm spins on nothing")
        shape = entry_reading(self.CUT_ENTRY, FedReading(consistent), self.declared_of_cut())
        self.assertEqual(shape[2], [], "a page that dropped one parameter in both places is self-consistent: %r" % (shape[2],))
        problems = set_problems(self.declared_of_cut(), rendered_params(consistent),
                                "the parameter table of the entry %r" % self.CUT_ENTRY)
        self.assertTrue(problems, "a formed page that disagrees with the declaration stayed green")
        self.assertIn(param, " ".join(problems))


# BLOCK-MODULE: block_partition


def block_partition():
    return (
        block("refusals",
              "拒绝臂：12 个入口 x 两个探针（一个借别处声明过的名字，一个谁都没声明过的名字）= 24 次彼此独立的解析期拒绝，每一次都是自己的一次进程启动与一个自己判的退出码；票 02 之前这里是 433 次（每个入口 x 每个任何入口声明过的名字，随产品规模二次方长）。产物路径：这一块里每条命令行只可能写它自己那个 refused-<入口>-<参数>.png（判据要求它根本不存在），反证那一条用的是自己的 counter-proof-refusal.png，与另外三块互不相交。",
              TheUndeclaredNameIsRefusedTest.test_a_name_the_entry_does_not_declare_is_refused_with_its_name,
              TheDeclarationDecidesWhatAnEntryTakesTest.test_each_entry_takes_every_name_it_declares_and_refuses_the_ones_it_does_not,
              ),

        block("declared-runs",
              "照着声明真跑：这一条把每个入口按它自己声明的全部参数真跑一遍（要真窗口的那两个入口由另一块判，两边逐条判的入口互不相交），它跑的命令行与另外三块跑的那些逐字不同。产物路径：declared-run-<入口>.png 与这一条用例自己带 tag 的样本文件（约束图 / 工程 / 运动 / 约束图回写 / 脚本）—— 与另外三块产物路径不相交、不共享可变状态。",
              TheDeclaredParametersReallyRunTheEntryTest.test_the_declared_parameters_really_run_the_entry,
              ),

        block("real-window-no-products",
              "要真窗口不留产物：无头下 viewport_render / gizmo_window 判否时必须一件产物都不留（一张看着像成功的图比一个非零码坏得多），而 EXPECTED_RUN_EXIT 那张表就是本模块谁归谁判的分工表：表里的入口由这一块判，不在表里的归 declared-runs。产物路径：real-window-<入口>.png 连同它的 .shot.png / .shot-before.png，与另外三块产物路径不相交、不共享可变状态。",
              TheDeclaredParametersReallyRunTheEntryTest.test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses,
              ),

        block("everything-else",
              "其余八条：入口表对可见集（含内部入口可调、假入口两向反证）、参数表两向且两段式渲染同一页、"
              "样本值完整性与 takes_value 那一格、新旧拼写是同一份实现、两个程序报同一个版本、第一段帮助里"
              "的全局旗子真的被收下、以及短读数的成形检查 —— 它们彼此独立的读数，共享的只是**一个进程**"
              "（同块必须共享的那些；票 07 把两条模块并成一条之后，两族的第二段渲染走的是同一本账）。"
              "产物路径：会落产物的那几条各写各的（same-path.png / default-size.png 与带 tag 的样本文件），"
              "彼此不相交、不共享可变状态。",
              TheEntryListIsTheDeclaredVisibleSetTest.test_the_list_is_exactly_the_declared_visible_set_and_the_internal_ones_stay_callable,
              TheEntryParameterTableIsTwoWayTest.test_the_rendered_set_equals_the_declared_set_for_every_entry_in_both_spellings,
              TheDeclaredParametersReallyRunTheEntryTest.test_every_declared_parameter_is_given_a_value_or_is_a_declared_flag,
              TheOldFormsKeepWorkingTest.test_each_entry_runs_and_the_old_spelling_says_the_same_thing,
              TheOldFormsKeepWorkingTest.test_the_version_entry_reports_the_facts_the_two_programs_share,
              TheOldFormsKeepWorkingTest.test_a_run_without_reason_is_refused_by_name,
              TheNamesTheHelpPrintsAreTakenTest.test_every_global_flag_the_first_stage_prints_is_taken,
              TheHelpPageProvesItsOwnShapeTest.test_a_short_reading_is_named_as_this_runs_reading_and_not_as_the_product,
              ),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
