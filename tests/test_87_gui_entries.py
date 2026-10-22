#!/usr/bin/env python3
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
    "python": {"script": os.path.join(ROOT, "tests", "blender", "empty_session_probe.py")},
    # 窗口探针的第二条输入只收文件（票 07）：样本值得是一个真在盘上的脚本，否则那一次跑在入口自己的
    # 参数那一步就拒了，量到的就不是"声明的全部参数真的跑得通"。
    "window_probe": {"script": os.path.join(ROOT, "tests", "blender", "empty_session_probe.py")},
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

NEEDS_A_REAL_WINDOW = {"window_probe": ("shot",)}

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
EXPECTED_VISIBILITY = {
    "version": "visible",
    "python": "visible",
    "screenshot": "visible",
    "self_test": "internal",
    "smoke_test": "internal",
    "timeline_window": "visible",
    "timeline_probe": "internal",
    "viewport_render": "visible",
    "rhi_probe": "internal",
    "window_probe": "internal",
    "gizmo_window": "visible",
    "gizmo_probe": "internal",
}


class TheEntryListIsTheDeclaredVisibleSetTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.help = help_render()
        cls.text = stage_text(None)
        cls.declared = read_declaration()
        cls.listed = listed_entries(cls.text)

    def visible_set(self, declared):
        return {name for name, visibility, _params in declared if visibility == "Visible"}

    def test_the_help_run_itself_is_green(self):
        self.assertEqual(self.help.returncode, 0, text_of(self.help))

    def test_the_declared_visibility_partition_is_the_contracted_one(self):
        got = {name: visibility.lower() for name, visibility, _params in read_declaration()}
        problems = []
        for name in sorted(set(EXPECTED_VISIBILITY) | set(got)):
            if name not in got:
                problems.append("%s: an entry the contract has, missing from the declaration table" % name)
            elif name not in EXPECTED_VISIBILITY:
                problems.append("%s: an extra entry in the declaration table (either write it into the contract"
                                " with a reason, or delete it)" % name)
            elif got[name] != EXPECTED_VISIBILITY[name]:
                problems.append("%s: the visibility is %r, the contract wants %r"
                                % (name, got[name], EXPECTED_VISIBILITY[name]))
        self.assertFalse(problems, "the partition of entry names / visibility does not match the contract: %s" % problems)

    def test_the_list_is_exactly_the_declared_visible_set(self):
        problems = set_problems(self.visible_set(self.declared), set(self.listed),
                                "the entry list (every visible entry has to be in it, no internal entry may be)")
        self.assertEqual(problems, [], "%s" % problems)

    def test_one_line_per_entry_and_each_line_carries_one_sentence(self):
        for name, summary in sorted(self.listed.items()):
            self.assertTrue(summary.strip(), "the line of the entry %r carries no prose (a name + one sentence of user-facing meaning)" % name)
            self.assertLessEqual(len(summary.encode("utf-8")), 160,
                                 "the line of the entry %r is too long: it has to be the one sentence of prose that fits on one screen" % name)

    def test_every_listed_entry_renders_its_own_parameter_table(self):
        for name in sorted(self.listed):
            proc = help_render(name)
            self.assertEqual(proc.returncode, 0,
                             "the entry %r in the list cannot even render its --help: %s" % (name, text_of(proc)))

    def test_the_reading_is_not_vacuous(self):
        self.assertGreaterEqual(len(self.declared), 4,
                                "only %d entries were read from the declaration table: the scan did not keep up with the code,"
                                " this criterion would become vacuous"
                                % len(self.declared))
        self.assertGreaterEqual(len(self.listed), 2,
                                "only %d entries were read from the list: the rendering read nothing, this criterion would"
                                " become vacuous" % len(self.listed))

    def test_dropping_one_entry_from_the_list_is_red_and_names_it(self):
        visible = self.visible_set(self.declared)
        for victim in sorted(self.listed):
            trimmed = {name: text for name, text in self.listed.items() if name != victim}
            problems = set_problems(visible, set(trimmed), "the entry list (after dropping %r)" % victim)
            self.assertTrue(problems, "after dropping the entry %r from the list this verdict is still green => it is vacuous" % victim)
            self.assertIn(victim, " ".join(problems))


class TheInternalEntriesAreCallableButNotListedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.help = help_render()
        cls.listed = listed_entries(stage_text(None))
        cls.internal = [(name, params) for name, visibility, params in read_declaration()
                        if visibility == "Internal"]

    def test_there_is_at_least_one_internal_entry_to_judge(self):
        self.assertTrue(self.internal,
                        "the declaration table holds not one internal entry: this criterion cannot judge that the internal entries are still callable")

    def test_no_internal_entry_is_in_the_list(self):
        listed = [name for name, _params in self.internal if name in self.listed]
        self.assertEqual(listed, [],
                         "an internal entry appears in the --help list (its one meaning is not to be in the list): %s" % listed)

    def test_each_internal_entry_still_renders_its_own_parameter_table(self):
        for name, params in self.internal:
            proc = help_render(name)
            blob = text_of(proc)
            self.assertEqual(proc.returncode, 0, "the --help of the internal entry %r must render: %s" % (name, blob))
            problems = set_problems(params, rendered_params(stage_text(name)),
                                         "the parameter table of the entry %r" % name)
            self.assertEqual(problems, [], "%s" % problems)

    def test_each_internal_entry_still_runs_and_refuses_what_it_does_not_declare(self):
        for name, params in self.internal:
            tag = "internal-%s" % name
            product = tmp_path("%s.png" % tag)
            rm(product)
            ran = run_entry_with_declared(name, params, product, tag)
            self.assertEqual(ran.returncode, 0,
                             "the internal entry %r must still be callable (the acceptance instrument relies on it): %s"
                             % (name, text_of(ran)))
            self.assertTrue(ran.stdout.strip(), "the internal entry %r ran without saying a single word" % name)
            rm(product)
            problems = refusal_problems(*undeclared_probe(name, params, INVENTED[0], product))
            self.assertEqual(problems, [], "the internal entry %r is callable yet does not refuse an"
                             " undeclared name the way every entry does: %s" % (name, problems))


class TheEntryParameterTableIsTwoWayTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.declared = read_declaration()

    def test_every_declared_parameter_is_given_a_value_or_is_a_declared_flag(self):
        # 互斥的参数不进样本命令行，但仍要在这里露面，免得「忘了配」与「有意不给」分不出来。
        problems = sample_material_problems(self.declared, SAMPLE_VALUES, NOT_TOGETHER_WITH, declared_flags())
        self.assertEqual(problems, [], "the completeness of the sample values: %s" % problems)

    def test_the_flag_reading_comes_from_the_declaration_and_goes_red_when_that_cell_is_flipped(self):
        flags = declared_flags()
        self.assertTrue(flags, "the declaration names no parameter that takes no value: this arm has no material")
        for name in sorted(flags):
            with self.subTest(parameter=name):
                flipped = declared_flags(flipped_declaration_reading(name))
                self.assertNotIn(name, flipped,
                                 "after flipping its takes_value cell the reader still calls %r a flag =>"
                                 " this reading is not the declaration's own" % name)
                problems = sample_material_problems(self.declared, SAMPLE_VALUES, NOT_TOGETHER_WITH, flipped)
                self.assertTrue(problems, "after the declaration says %r takes a value this verdict is still"
                                " green => the completeness does not read that cell" % name)
                self.assertIn(name, " ".join(problems))

    def test_the_rendered_set_equals_the_declared_set_for_every_entry(self):
        for name, visibility, params in self.declared:
            with self.subTest(entry=name):
                proc = help_render(name)
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 0, "--help %s must be green: %s" % (name, blob))
                problems = set_problems(params, rendered_params(stage_text(name)),
                                         "the parameter table of the entry %r" % name)
                self.assertFalse(problems, "%s (visibility %s)" % (problems, visibility))

    def test_both_spellings_of_the_second_stage_render_the_same_text(self):
        for name, _visibility, _params in self.declared:
            with self.subTest(entry=name):
                first = help_render(name)
                second = run_gui(name, "--help")
                self.assertEqual(first.returncode, 0, text_of(first))
                self.assertEqual(second.returncode, 0, text_of(second))
                self.assertEqual(first.stdout, second.stdout,
                                 "--help %s and %s --help do not render the same table" % (name, name))

    def test_a_name_the_entry_does_not_declare_is_refused_with_its_name(self):
        for index, (name, _visibility, params) in enumerate(self.declared):
            unknown = (borrowed_probe(self.declared, name, index), INVENTED[index % len(INVENTED)])
            for probe in unknown:
                with self.subTest(entry=name, parameter=probe):
                    problems = refusal_problems(*undeclared_probe(name, params, probe))
                    self.assertEqual(problems, [], "%s" % problems)

    def test_the_refusal_judgement_goes_red_on_each_of_its_four_readings(self):
        entry, _visibility, params = self.declared[0]
        probe = INVENTED[0]
        product = tmp_path("counter-proof-refusal.png")
        name, product, argv, proc = undeclared_probe(entry, params, probe, product)
        self.assertEqual(refusal_problems(name, product, argv, proc), [],
                         "this counter-evidence starts from a red reading => it has no material")

        ran = refusal_problems(name, product, argv, doctored(proc, returncode=0))
        self.assertEqual(len(ran), 1, "only the exit code moved, so exactly one reading may go red: %s" % ran)
        self.assertIn(name, " ".join(ran))

        anonymous = doctored(proc, stderr="[FAIL] entry '%s' takes --key value arguments, got this one: 1\n" % entry)
        hidden = refusal_problems(name, product, argv, anonymous)
        self.assertEqual(len(hidden), 1, "only the sentence moved, so exactly one reading may go red: %s" % hidden)
        self.assertIn(name, " ".join(hidden))

        chattered = refusal_problems(name, product, argv, doctored(proc, stdout="half a screen of conclusions\n"))
        self.assertEqual(len(chattered), 1, "%s" % chattered)
        self.assertIn("stdout", " ".join(chattered))

        try:
            with open(product, "w", encoding="utf-8") as handle:
                handle.write("a product that should not be there\n")
            left = refusal_problems(name, product, argv, proc)
        finally:
            rm(product)
        self.assertEqual(len(left), 1, "only the product appeared, so exactly one reading may go red: %s" % left)
        self.assertIn(os.path.basename(product), " ".join(left))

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
                if name == "screenshot":
                    self.assertTrue(os.path.isfile(product),
                                    "the screenshot path wrote no product: %s" % blob)
                    self.assertEqual(png_ihdr(product)[:2], (320, 240),
                                     "the product is not of the size given by --size: %s" % blob)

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

    def test_leaving_a_parameter_out_uses_the_declared_default(self):
        os.makedirs(TMP, exist_ok=True)
        product = tmp_path("default-size.png")
        rm(product)
        proc = run_gui("screenshot", "--output", product)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertTrue(os.path.isfile(product), "without --size the screenshot wrote no product: %s" % blob)
        self.assertEqual(png_ihdr(product)[:2], (1280, 800), blob)

    def test_dropping_one_parameter_from_the_rendered_table_is_red_and_names_it(self):
        for name, _visibility, params in self.declared:
            if not params:
                continue
            proc = help_render(name)
            rendered = rendered_params(stage_text(name))
            for victim in rendered:
                trimmed = [item for item in rendered if item != victim]
                problems = set_problems(params, trimmed,
                                        "the parameter table of the entry %r (after dropping %r)" % (name, victim))
                self.assertTrue(problems, "after dropping %r the two-way verdict is still green => it is vacuous" % victim)
                self.assertIn(victim, " ".join(problems))

    def test_inventing_one_parameter_in_the_rendered_table_is_red_and_names_it(self):
        for name, _visibility, params in self.declared:
            with self.subTest(entry=name):
                proc = help_render(name)
                extra = rendered_params(stage_text(name)) + ["not_declared"]
                problems = set_problems(params, extra, "the parameter table of the entry %r (one rendered too many)" % name)
                self.assertTrue(problems, "after rendering one more parameter the two-way verdict is still green => it is vacuous")
                self.assertIn("not_declared", " ".join(problems))


class TheEntryAndTheOldSpellingAreOneImplementationTest(unittest.TestCase):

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

    def test_the_screenshot_entry_and_the_old_screenshot_flag_are_one_implementation(self):
        product = tmp_path("same-path.png")
        rm(product)
        new_form = run_gui("screenshot", "--output", product, "--size", "320x240")
        self.assertEqual(new_form.returncode, 0, text_of(new_form))
        self.assertTrue(os.path.isfile(product), "the new spelling wrote no product: %s" % text_of(new_form))
        with open(product, "rb") as handle:
            new_bytes = handle.read()
        self.assertEqual(png_ihdr(product)[:2], (320, 240), text_of(new_form))
        rm(product)
        old_form = run_gui("--screenshot", product, "--screenshot-size", "320x240")
        self.assertEqual(old_form.returncode, 0, text_of(old_form))
        self.assertTrue(os.path.isfile(product), "the old spelling wrote no product: %s" % text_of(old_form))
        with open(product, "rb") as handle:
            old_bytes = handle.read()
        problem = same_run_problem(new_form, old_form, "mmdm_gui screenshot", "mmdm_gui --screenshot")
        self.assertIsNone(problem, problem)
        self.assertEqual(new_bytes, old_bytes, "the two spellings produce different PNG bytes => they are not one and the same implementation")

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

    def test_a_one_character_drift_between_the_two_spellings_would_be_red(self):
        new_form = run_gui("version")
        old_form = run_gui("--version")
        self.assertIsNone(same_run_problem(new_form, old_form, "the new spelling", "the old spelling"),
                          "the control group (the two command lines are identical right now) is red to begin with => this verdict has no resolving power")
        drifted = subprocess.CompletedProcess(new_form.args, new_form.returncode,
                                              (new_form.stdout or "") + "x", new_form.stderr)
        problem = same_run_problem(drifted, old_form, "the new spelling (one byte more)",
                                 "the old spelling")
        self.assertIsNotNone(problem, "after the two command lines differ by one byte the criterion is still green => it is vacuous")
        self.assertIn("is not the same", problem)


class TheOldFormsKeepWorkingTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)

    def test_the_four_old_spellings_still_run(self):
        version = run_gui("--version")
        self.assertEqual(version.returncode, 0, text_of(version))
        qt = [match.groupdict() for match in
              (QT_LINE.match(line.strip()) for line in version.stdout.splitlines()) if match]
        self.assertTrue(qt, text_of(version))
        self_test = run_gui("--self-test")
        self.assertEqual(self_test.returncode, 0, text_of(self_test))
        window = WINDOW_FACT.search(self_test.stdout)
        self.assertIsNotNone(window, text_of(self_test))
        self.assertGreater(int(window.group("w")), 0, text_of(self_test))
        smoke = run_gui("--smoke-test")
        self.assertEqual(smoke.returncode, 0, text_of(smoke))
        widgets = KEY_WIDGET_FACT.search(smoke.stdout)
        self.assertIsNotNone(widgets, text_of(smoke))
        self.assertEqual(widgets.group("found"), widgets.group("total"), text_of(smoke))
        product = tmp_path("old-spelling.png")
        rm(product)
        shot = run_gui("--screenshot", product, "--screenshot-size", "320x240")
        self.assertEqual(shot.returncode, 0, text_of(shot))
        self.assertEqual(png_ihdr(product)[:2], (320, 240), text_of(shot))

    def test_the_short_spellings_still_run(self):
        for argv in (["-v"], ["-h"]):
            with self.subTest(argv=argv):
                proc = run_gui(*argv)
                self.assertEqual(proc.returncode, 0, text_of(proc))
                self.assertTrue(proc.stdout.strip(), text_of(proc))

    def test_help_still_refuses_a_surplus_argument_with_exit_two(self):
        proc = run_gui("--help", "junk")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("junk", blob, blob)
        self.assertEqual(proc.stdout, "", proc.stdout)

    def test_a_name_that_is_no_entry_is_refused_by_name(self):
        proc = run_gui("no_such_entry")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("no_such_entry", blob, blob)


# 协议注入类动词只作为内部入口的 op 脚本存在，面向用户的那一面一个字都不许有。
# pose: 是 keypose: 的子串，拿它当名字会误判。
INJECTION_VERBS = ("open-model:", "open-motion:", "open-project:", "save-project:",
                   "export-baked-vmd:", "outline:", "pixel-of:", "view-mouse:press:",
                   "view-mouse:move:", "view-mouse:release", "view-mouse:wheel:",
                   "orbit:", "pan:", "zoom:", "align-camera", "assemble", "ledger",
                   "dump-bones:", "play:", "trigger:", "frame:")
PROBE_ENTRY = "window_probe"
#   自己那套 --op 参数面的入口：撤的是窗口探针那套动词，这几个入口的参数面一个字都不动。
THE_ENTRIES_THAT_OWN_AN_OP_PARAMETER = ("gizmo_probe", "gizmo_window", "viewport_render")


class TheInjectionVerbsLiveBehindAnInternalEntryTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()
        cls.help = help_render()
        cls.listed = listed_entries(stage_text(None))

    def test_the_verifying_entry_is_declared_internal(self):
        visibility = {name: kind for name, kind, _params in self.declared}
        self.assertEqual(visibility.get(PROBE_ENTRY), "Internal",
                         "the entry of the protocol injection verbs must be internal (visibility %r)" % visibility.get(PROBE_ENTRY))
        self.assertNotIn(PROBE_ENTRY, self.listed,
                         "an internal entry appears in the --help list: %s" % self.listed)

    def test_no_injection_verb_is_in_the_user_facing_help(self):
        blob = self.help.stdout
        hits = [verb for verb in INJECTION_VERBS if verb in blob]
        self.assertEqual(hits, [],
                         "those protocol injection verbs appear in --help (the user-facing side): %s" % hits)

    def test_no_injection_verb_is_in_any_visible_entry_help(self):
        hits = []
        for name, visibility, _params in self.declared:
            if visibility != "Visible":
                continue
            table = stage_text(name)
            hits += ["%s/%s" % (name, verb) for verb in INJECTION_VERBS if verb in table]
        self.assertEqual(hits, [],
                         "a protocol injection verb appears in the help of a **visible** entry: %s" % hits)

    def test_the_owning_internal_entry_documents_its_one_input(self):
        helped = stage_text(PROBE_ENTRY)
        self.assertIn("--script <value>", helped,
                      "the own help of %r does not declare its one input:\n%s" % (PROBE_ENTRY, helped))
        self.assertNotIn("--op", helped,
                         "the own help of %r still declares the retired input:\n%s" % (PROBE_ENTRY, helped))
        self.assertNotIn("op grammar", helped,
                         "the own help of %r still renders a verb grammar:\n%s" % (PROBE_ENTRY, helped))

    def test_the_retired_input_is_refused_by_name_and_points_at_the_one_input(self):
        refused = run_gui(PROBE_ENTRY, "--op", "trigger:mmdm_action_new_project")
        blob = (refused.stdout or "") + (refused.stderr or "")
        self.assertEqual(refused.returncode, 2, text_of(refused))
        self.assertIn("--op", blob, "the refusal does not name the input it was given: %s" % blob)
        self.assertIn("--script", blob, "the refusal does not name the input this entry takes: %s" % blob)
        self.assertIn("the old verb dialect is gone", blob, blob)
        self.assertNotIn("[STEP]", (refused.stdout or ""),
                         "a refusal means nothing at all happened:\n%s" % blob)

    def test_the_entries_that_own_an_op_parameter_keep_it(self):
        #   撤的是窗口探针那套动词；这几个入口的 --op 是它们自己的参数面。
        for name in THE_ENTRIES_THAT_OWN_AN_OP_PARAMETER:
            with self.subTest(entry=name):
                self.assertIn("--op <value>", stage_text(name),
                              "the own help of %r no longer declares its --op parameter:\n%s"
                              % (name, stage_text(name)))
                self.assertIn("op", declared_params_of(name),
                              "the entry table of %r no longer declares its --op parameter" % name)


class TheRealWindowParametersAreStillCollectedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()
        os.makedirs(TMP, exist_ok=True)

    def test_the_table_of_real_window_parameters_matches_the_declarations(self):
        for name, _visibility, params in self.declared:
            wanted = sorted(p for p in params if p in NEEDS_A_REAL_WINDOW.get(name, ()))
            got = sorted(NEEDS_A_REAL_WINDOW.get(name, ()))
            with self.subTest(entry=name):
                problems = set_problems(got, wanted, "the parameters that need a real window in the entry %r" % name)
                self.assertEqual(problems, [], "%s" % problems)

    def test_the_parameter_is_collected_and_the_run_refuses_it_by_name(self):
        for name, wanted in sorted(NEEDS_A_REAL_WINDOW.items()):
            params = declared_params(name, self.declared)
            self.assertEqual(sorted(wanted), sorted(p for p in wanted if p in params),
                             "the entry %r does not declare %s" % (name, wanted))
            for param in wanted:
                with self.subTest(entry=name, parameter=param):
                    tag = "real-window-param-%s-%s" % (name, param)
                    product = tmp_path("%s.png" % tag)
                    rm(product)
                    if "ik-graph" in params:
                        derived_graph_for(tag)
                    argv = [name]
                    overrides = ENTRY_SAMPLE_OVERRIDES.get(name, {})
                    for other in params:
                        if other == param:
                            continue
                        # 每个入口的那几个样本值（一个只收文件的参数得给一个真在盘上的文件）与
                        # run_entry_with_declared 读同一张表：两条判据说的必须是同一份"其余参数"。
                        value = overrides[other] if other in overrides else sample_value(other, tag)
                        argv += ["--" + other, value]
                    argv += ["--" + param, product]
                    proc = run_gui(*argv)
                    blob = text_of(proc)
                    self.assertNotEqual(proc.returncode, 0,
                                        "%r accepted %r yet gave another verdict: %s" % (name, param, blob))
                    self.assertIn("--" + param, proc.stderr or "",
                                  "the refusal must name that parameter: %s" % (proc.stderr or ""))
                    self.assertNotEqual(proc.stdout, "",
                                       "the parameter was accepted (the script really ran), it is not a parse-time refusal: %s" % proc.stdout)
                    self.assertFalse(os.path.exists(product),
                                     "the refusal left a product behind: %s" % product)


class TheNamesTheHelpPrintsAreDeclaredTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()
        cls.stage1, cls.stages = both_stages(cls.declared)

    def test_the_two_stages_are_not_empty(self):
        self.assertTrue(self.stage1.strip())
        self.assertGreaterEqual(len(self.stages), 8, "only %d entries rendered a second stage" % len(self.stages))

    def test_no_stage_prints_a_name_no_declaration_has(self):
        problems = table_problems(self.declared, self.stages)
        self.assertEqual(problems, [],
                         "%d name(s) of the help stages are not in the declaration table:\n%s"
                         % (len(problems), "\n".join(problems)))

    def test_a_name_put_into_a_rendered_stage_is_red_and_names_it(self):
        entry = self.declared[0][0]
        params = declared_params(entry, self.declared)
        printed = {head.lstrip("-") for head in line_head_names(self.stages[entry])}
        self.assertEqual(sorted(printed - set(params)), [],
                         "this counter-proof starts from a non-empty difference => the healthy tree is already red")

        smuggled = "  --gizmo-dump <file.json>   a data path no declaration has any more"
        lines = self.stages[entry].split("\n")
        at = lines.index(PARAMS_HEADING) + 1
        copy_path = tmp_path("stage-%s-with-an-undeclared-name.help" % entry)
        os.makedirs(TMP, exist_ok=True)
        with open(copy_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(lines[:at] + [smuggled] + lines[at:]))
        with open(copy_path, encoding="utf-8") as handle:
            copy_text = handle.read()

        self.assertEqual(sorted({head.lstrip("-") for head in line_head_names(copy_text)} - set(params)),
                         ["gizmo-dump"],
                         "the constructed site does not hold exactly the one undeclared name")

        broken = dict(self.stages)
        broken[entry] = copy_text
        problems = table_problems(self.declared, broken)
        self.assertTrue(problems, "after a stage prints an undeclared name this verdict is still green => it is vacuous")
        self.assertIn("gizmo-dump", " ".join(problems))
        self.assertIn(entry, " ".join(problems), "when it goes red it has to name which entry: %s" % problems)

    def test_a_name_the_declaration_has_and_a_stage_drops_is_red_and_names_it(self):
        checked = 0
        for entry, _visibility, params in self.declared:
            if not params:
                continue
            victim = params[0]
            trimmed = dict(self.stages)
            trimmed[entry] = "\n".join(line for line in self.stages[entry].split("\n")
                                       if not starts_with(line, "--" + victim))
            problems = table_problems(self.declared, trimmed)
            checked += 1
            self.assertTrue(problems, "entry %s: the two-way verdict is still green after dropping %s => it is vacuous"
                            % (entry, victim))
            self.assertIn(victim, " ".join(problems))
        self.assertGreaterEqual(checked, 8,
                                "only %d entries were walked, the traversal did not cover them all" % checked)

    def test_every_global_flag_the_first_stage_prints_is_taken(self):
        problems = []
        for name in sorted(line_head_names(self.stage1)):
            if not global_flag_taken(name.lstrip("-")):
                problems.append("the first-stage help starts a line with %s: the binary does not take it -- %s"
                                % (name, global_flag_note(name.lstrip("-"))))
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_control_name_itself_reads_as_not_accepted(self):
        self.assertFalse(global_flag_taken(CONTROL_GLOBAL_NAME),
                         "the control %s reads as \"accepted\" => this criterion has no teeth" % CONTROL_GLOBAL)

    def test_the_reading_is_not_vacuous(self):
        heads = set(line_head_names(self.stage1))
        for text in self.stages.values():
            heads.update(line_head_names(text))
        self.assertGreaterEqual(len(heads), 20,
                                "only %d long names start a line across the two help stages => this criterion cannot see anything" % len(heads))
        self.assertGreaterEqual(len(PROBE_CACHE), len(self.declared),
                                "only %d entries were really probed but the declaration table has %d"
                                % (len(PROBE_CACHE), len(self.declared)))
        self.assertGreaterEqual(len(GLOBAL_CACHE), 2,
                                "only %d names of the first stage were really run" % len(GLOBAL_CACHE))


class TheNamesTheEntryDeclaresAreAcceptedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()

    def test_each_entry_takes_every_name_it_declares(self):
        problems = []
        for entry, _visibility, params in self.declared:
            argv, proc = probe_reading(entry, params)
            problems += taken_problems(entry, params, argv, proc)
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_probe_reading_goes_red_on_each_of_its_four_readings(self):
        found = [own for name, _visibility, own in self.declared if name == "screenshot"]
        self.assertEqual(len(found), 1, "the entry this counter-evidence is built on is gone from the table")
        entry, params = "screenshot", found[0]
        self.assertGreaterEqual(len(params), 2, "this counter-evidence needs an entry with two declared names")
        argv, proc = probe_reading(entry, params)
        self.assertEqual(taken_problems(entry, params, argv, proc), [],
                         "this counter-evidence starts from a red reading => it has no material")

        ran = taken_problems(entry, params, argv, doctored(proc, returncode=0))
        self.assertEqual(len(ran), 1, "only the exit code moved, so exactly one reading may go red: %s" % ran)
        self.assertIn("rc=0", " ".join(ran))

        chattered = taken_problems(entry, params, argv, doctored(proc, stdout="half a screen of conclusions\n"))
        self.assertEqual(len(chattered), 1, "%s" % chattered)
        self.assertIn("stdout", " ".join(chattered))

        drifted = (proc.stderr or "").replace("--" + ", --".join(params), "--" + params[0])
        self.assertNotEqual(drifted, proc.stderr, "the declares clause is not where this arm looks for it")
        shifted = taken_problems(entry, params, argv, doctored(proc, stderr=drifted))
        self.assertTrue(shifted, "after the binary stops saying it declares %r this verdict is still green => it is vacuous"
                        % params[1])
        self.assertIn(params[1], " ".join(shifted))

        stopped = (proc.stderr or "").replace("has no parameter --" + CONTROL_PARAM,
                                              "has no parameter --" + params[0])
        self.assertNotEqual(stopped, proc.stderr, "the refusal subject is not where this arm looks for it")
        wrong = taken_problems(entry, params, argv, doctored(proc, stderr=stopped))
        self.assertTrue(wrong, "after the binary stops at a declared name this verdict is still green => it is vacuous")
        self.assertIn(params[0], " ".join(wrong))
        self.assertNotIn(CONTROL_PARAM, " ".join(wrong), "the wrong name went red, not the one that was moved")


FAKE_ENTRY = ("fake_probe", "Visible", ["made_up_param"])


class AFakeEntryShowsUpInBothStagesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.declared = read_declaration()
        cls.stage1, cls.stages = both_stages(cls.declared)
        cls.fake_name, cls.fake_visibility, cls.fake_params = FAKE_ENTRY

    def visible_set(self, declared):
        return {name for name, visibility, _params in declared if visibility == "Visible"}

    def test_the_fake_entry_is_nowhere_in_the_product(self):
        self.assertNotIn(self.fake_name, self.visible_set(self.declared))
        self.assertNotIn(self.fake_name, listed_entries(self.stage1))
        refused = run_gui(self.fake_name)
        self.assertEqual(refused.returncode, 2,
                         "the fake entry %r can be called today (rc=%d)" % (self.fake_name, refused.returncode))

    def test_adding_it_to_the_declaration_makes_the_same_check_red_and_names_it(self):
        declared = list(self.declared) + [FAKE_ENTRY]
        visible = self.visible_set(declared)
        listed = set(listed_entries(self.stage1))
        problems = set_problems(visible, listed, "the first-stage list (after adding the fake entry %s)" % self.fake_name)
        self.assertTrue(problems, "after adding the fake entry into the declaration the two-way verdict is still green => it is vacuous")
        joined = " ".join(problems)
        self.assertIn(self.fake_name, joined, "when it goes red it has to name which entry it is: %s" % joined)
        self.assertEqual(run_gui("--help", self.fake_name).returncode, 2,
                         "the second stage of the fake entry %r rendered after all" % self.fake_name)
        self.assertNotIn(self.fake_name, self.stages,
                         "the fake entry %r suddenly has its own second stage" % self.fake_name)


# 帮助偶发短读不能当成产品没渲染：先过成形检查，不成形就记未判定。
class TheHelpPageProvesItsOwnShapeTest(unittest.TestCase):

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

    def test_a_complete_reading_is_judged_well_formed(self):
        for label, _proc, problems in self.readings():
            self.assertEqual(problems, [], "%s was judged short although it is the real reading" % label)
        require_well_formed(self.readings())
        self.assertEqual(entry_listing_text(self.listing_proc), self.listing)
        self.assertEqual(entry_page_text(self.page_proc, self.CUT_ENTRY, self.declared_of_cut()), self.page)

    def test_a_page_that_lost_its_last_parameter_row_is_named_as_this_runs_reading(self):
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

    def test_a_listing_that_lost_its_tail_is_named_as_this_runs_reading(self):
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

    def test_without_the_shape_check_the_same_short_page_blames_the_product(self):
        page = self.cut_page()
        dropped = self.declared_of_cut()[-1]
        problems = set_problems(self.declared_of_cut(), rendered_params(page),
                                "the parameter table of the entry %r" % self.CUT_ENTRY)
        print("[T87-reading] the same page without the shape check: %s" % " / ".join(problems))
        self.assertTrue(problems, "the cut page has to come out as today's wording without the check")
        self.assertIn("declared but not rendered", " ".join(problems))
        self.assertIn(dropped, " ".join(problems))
        self.assertNotIn(SHORT_READING_MARK, " ".join(problems))

    def test_a_page_that_dropped_one_parameter_everywhere_is_formed_and_still_reds(self):
        param = self.declared_of_cut()[-1]
        page = self.page_without(param)
        self.assertNotEqual(page, self.page, "this sample shows no change => the arm spins on nothing")
        shape = entry_reading(self.CUT_ENTRY, FedReading(page), self.declared_of_cut())
        self.assertEqual(shape[2], [],
                         "a page that dropped one parameter in both places is self-consistent: %r" % (shape[2],))
        problems = set_problems(self.declared_of_cut(), rendered_params(page),
                                "the parameter table of the entry %r" % self.CUT_ENTRY)
        print("[T87-reading] a self-consistent page without --%s: %s" % (param, " / ".join(problems)))
        self.assertTrue(problems, "a formed page that disagrees with the declaration stayed green")
        self.assertIn(param, " ".join(problems))


# BLOCK-MODULE: block_partition


def block_partition():
    return (
        block("refusals",
              "拒绝臂：12 个入口 x 两个探针（一个借别处声明过的名字，一个谁都没声明过的名字）= 24 次彼此独立的解析期拒绝，每一次都是自己的一次进程启动与一个自己判的退出码；票 02 之前这里是 433 次（每个入口 x 每个任何入口声明过的名字，随产品规模二次方长）。产物路径：这一块里每条命令行只可能写它自己那个 refused-<入口>-<参数>.png（判据要求它根本不存在），反证那一条用的是自己的 counter-proof-refusal.png，与另外三块互不相交。",
              TheEntryParameterTableIsTwoWayTest.test_a_name_the_entry_does_not_declare_is_refused_with_its_name,
              TheEntryParameterTableIsTwoWayTest.test_the_refusal_judgement_goes_red_on_each_of_its_four_readings,
              ),

        block("declared-runs",
              "照着声明真跑：这一条把每个入口按它自己声明的全部参数真跑一遍（要真窗口的那两个入口由另一块判，两边逐条判的入口互不相交），它跑的命令行与另外三块跑的那些逐字不同。产物路径：declared-run-<入口>.png 与这一条用例自己带 tag 的样本文件（约束图 / 工程 / 运动 / 约束图回写 / 脚本）—— 与另外三块产物路径不相交、不共享可变状态。",
              TheEntryParameterTableIsTwoWayTest.test_the_declared_parameters_really_run_the_entry,
              ),

        block("real-window-no-products",
              "要真窗口不留产物：无头下 viewport_render / gizmo_window 判否时必须一件产物都不留（一张看着像成功的图比一个非零码坏得多），而 EXPECTED_RUN_EXIT 那张表就是本模块谁归谁判的分工表：表里的入口由这一块判，不在表里的归 declared-runs。产物路径：real-window-<入口>.png 连同它的 .shot.png / .shot-before.png，与另外三块产物路径不相交、不共享可变状态。",
              TheEntryParameterTableIsTwoWayTest.test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses,
              ),

        block("everything-else",
              "其余四十来条：两段式帮助的渲染、可见 / 内部划分、内部入口仍可调用、新旧拼写是同一份实现、默认值、帮助与声明之间的那个差（双向，含构造出来的非零现场）、每入口一条探针、那套退役的动词不在任何可见面上、自己的 --op 参数面仍属那三个入口 —— 它们彼此独立的读数，共享的只是**一个进程**（同块必须共享的那些；票 07 把两条模块并成一条之后，两族的第二段渲染走的是同一本账，所以它们必须是同一块）。产物路径：会落产物的那几条各写各的（internal-<入口>.png / default-size.png / same-path.png / old-spelling.png / real-window-param-window_probe-shot.png / stage-<入口>-with-an-undeclared-name.help，以及带 tag 的样本文件），彼此不相交、不共享可变状态。",
              TheEntryAndTheOldSpellingAreOneImplementationTest.test_a_one_character_drift_between_the_two_spellings_would_be_red,
              TheEntryAndTheOldSpellingAreOneImplementationTest.test_each_entry_runs_and_the_old_spelling_says_the_same_thing,
              TheEntryAndTheOldSpellingAreOneImplementationTest.test_the_screenshot_entry_and_the_old_screenshot_flag_are_one_implementation,
              TheEntryAndTheOldSpellingAreOneImplementationTest.test_the_version_entry_reports_the_facts_the_two_programs_share,
              TheEntryListIsTheDeclaredVisibleSetTest.test_dropping_one_entry_from_the_list_is_red_and_names_it,
              TheEntryListIsTheDeclaredVisibleSetTest.test_every_listed_entry_renders_its_own_parameter_table,
              TheEntryListIsTheDeclaredVisibleSetTest.test_one_line_per_entry_and_each_line_carries_one_sentence,
              TheEntryListIsTheDeclaredVisibleSetTest.test_the_declared_visibility_partition_is_the_contracted_one,
              TheEntryListIsTheDeclaredVisibleSetTest.test_the_help_run_itself_is_green,
              TheEntryListIsTheDeclaredVisibleSetTest.test_the_list_is_exactly_the_declared_visible_set,
              TheEntryListIsTheDeclaredVisibleSetTest.test_the_reading_is_not_vacuous,
              TheEntryParameterTableIsTwoWayTest.test_both_spellings_of_the_second_stage_render_the_same_text,
              TheEntryParameterTableIsTwoWayTest.test_dropping_one_parameter_from_the_rendered_table_is_red_and_names_it,
              TheEntryParameterTableIsTwoWayTest.test_every_declared_parameter_is_given_a_value_or_is_a_declared_flag,
              TheEntryParameterTableIsTwoWayTest.test_inventing_one_parameter_in_the_rendered_table_is_red_and_names_it,
              TheEntryParameterTableIsTwoWayTest.test_leaving_a_parameter_out_uses_the_declared_default,
              TheEntryParameterTableIsTwoWayTest.test_the_flag_reading_comes_from_the_declaration_and_goes_red_when_that_cell_is_flipped,
              TheEntryParameterTableIsTwoWayTest.test_the_rendered_set_equals_the_declared_set_for_every_entry,
              TheInjectionVerbsLiveBehindAnInternalEntryTest.test_no_injection_verb_is_in_any_visible_entry_help,
              TheInjectionVerbsLiveBehindAnInternalEntryTest.test_no_injection_verb_is_in_the_user_facing_help,
              TheInjectionVerbsLiveBehindAnInternalEntryTest.test_the_entries_that_own_an_op_parameter_keep_it,
              TheInjectionVerbsLiveBehindAnInternalEntryTest.test_the_owning_internal_entry_documents_its_one_input,
              TheInjectionVerbsLiveBehindAnInternalEntryTest.test_the_retired_input_is_refused_by_name_and_points_at_the_one_input,
              TheInjectionVerbsLiveBehindAnInternalEntryTest.test_the_verifying_entry_is_declared_internal,
              TheInternalEntriesAreCallableButNotListedTest.test_each_internal_entry_still_renders_its_own_parameter_table,
              TheInternalEntriesAreCallableButNotListedTest.test_each_internal_entry_still_runs_and_refuses_what_it_does_not_declare,
              TheInternalEntriesAreCallableButNotListedTest.test_no_internal_entry_is_in_the_list,
              TheInternalEntriesAreCallableButNotListedTest.test_there_is_at_least_one_internal_entry_to_judge,
              TheNamesTheEntryDeclaresAreAcceptedTest.test_each_entry_takes_every_name_it_declares,
              TheNamesTheEntryDeclaresAreAcceptedTest.test_the_probe_reading_goes_red_on_each_of_its_four_readings,
              TheNamesTheHelpPrintsAreDeclaredTest.test_a_name_put_into_a_rendered_stage_is_red_and_names_it,
              TheNamesTheHelpPrintsAreDeclaredTest.test_a_name_the_declaration_has_and_a_stage_drops_is_red_and_names_it,
              TheNamesTheHelpPrintsAreDeclaredTest.test_every_global_flag_the_first_stage_prints_is_taken,
              TheNamesTheHelpPrintsAreDeclaredTest.test_no_stage_prints_a_name_no_declaration_has,
              TheNamesTheHelpPrintsAreDeclaredTest.test_the_control_name_itself_reads_as_not_accepted,
              TheNamesTheHelpPrintsAreDeclaredTest.test_the_reading_is_not_vacuous,
              TheNamesTheHelpPrintsAreDeclaredTest.test_the_two_stages_are_not_empty,
              TheOldFormsKeepWorkingTest.test_a_name_that_is_no_entry_is_refused_by_name,
              TheOldFormsKeepWorkingTest.test_help_still_refuses_a_surplus_argument_with_exit_two,
              TheOldFormsKeepWorkingTest.test_the_four_old_spellings_still_run,
              TheOldFormsKeepWorkingTest.test_the_short_spellings_still_run,
              TheRealWindowParametersAreStillCollectedTest.test_the_parameter_is_collected_and_the_run_refuses_it_by_name,
              TheRealWindowParametersAreStillCollectedTest.test_the_table_of_real_window_parameters_matches_the_declarations,
              AFakeEntryShowsUpInBothStagesTest.test_the_fake_entry_is_nowhere_in_the_product,
              AFakeEntryShowsUpInBothStagesTest.test_adding_it_to_the_declaration_makes_the_same_check_red_and_names_it,
              TheHelpPageProvesItsOwnShapeTest.test_a_complete_reading_is_judged_well_formed,
              TheHelpPageProvesItsOwnShapeTest.test_a_listing_that_lost_its_tail_is_named_as_this_runs_reading,
              TheHelpPageProvesItsOwnShapeTest.test_a_page_that_dropped_one_parameter_everywhere_is_formed_and_still_reds,
              TheHelpPageProvesItsOwnShapeTest.test_a_page_that_lost_its_last_parameter_row_is_named_as_this_runs_reading,
              TheHelpPageProvesItsOwnShapeTest.test_without_the_shape_check_the_same_short_page_blames_the_product,
              ),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
