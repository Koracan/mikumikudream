#!/usr/bin/env python3
"""收集层：档位登记表、环境口子、模块发现、用例套件与环境边界。

它是 tests/run_all.py 拆出来的一层；run_all.py 是入口，把这些名字原样再导出，
所以 `import run_all` 看到的表面与拆分之前一样。
"""
import glob
import json
import os
import re
import sys
import time
import unittest

import tmp_root

# 逐用例的「这一次判不了」住同层的 `not_judged.py` —— 机器那半（这一份）从那里 import 来**接住**它，
# 判据从那里 import 来**抛**它：箭头是 判据 → 那一份 ← 机器那半，**判据不 import 机器那半**。
from not_judged import NotJudged  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def perf_target():
    """块的目标时长（秒）：**生效值** = 环境覆盖口子给的值，否则是那个具名常量。

    口子与 STALL_TIMEOUT_ENV 同类，理由也一样：判据要在几秒内测「超了」与「没超」这两种
    情形，**不许**为了测它真睡 30 秒。写坏的值（不是数 / ≤ 0）当作没给：提示门槛坏掉不许把
    整跑带崩，也绝不许让它悄悄变成「永不超」。
    """
    try:
        given = float(os.environ.get(PERF_TARGET_ENV, PERF_TARGET_SECONDS))
    except (TypeError, ValueError):
        return float(PERF_TARGET_SECONDS)
    return given if given > 0.0 else float(PERF_TARGET_SECONDS)


def perf_target_text():
    """头部那个 perf-target 键的值：**生效值**，以及它从哪来（被口子改过就说清是谁改的）。"""
    override = os.environ.get(PERF_TARGET_ENV)
    if override:
        return "%gs (overridden by $%s)" % (perf_target(), PERF_TARGET_ENV)
    return "%gs" % perf_target()


ENV_VALUE_PREVIEW = 120


def environment_delta(before, after):
    changed = []
    for key in sorted(set(before) | set(after)):
        old, new = before.get(key), after.get(key)
        if old != new:
            changed.append((key, old, new))
    return changed


def environment_value(value):
    if value is None:
        return "missing"
    if len(value) > ENV_VALUE_PREVIEW:
        return "%r... (%d chars in total)" % (value[:ENV_VALUE_PREVIEW], len(value))
    return repr(value)


def environment_boundary_reason(label, changed):
    return ("the environment did not go back to what it was before this case ran (module %s): %s. A case that changed the environment must restore it in a finally / with block, "
            "and keys that did not exist before have to be deleted again (otherwise nobody knows what environment the later modules ran in)."
            % (label, "; ".join("%s was %s before, %s after"
                                % (key, environment_value(old), environment_value(new))
                                for key, old, new in changed)))


class EnvironmentBoundarySuite(unittest.TestSuite):
    """一层**逐用例**的环境边界：契约是「改了环境的**那条用例**自己把它放回去」。

    判决落在**真凶那条用例**身上 —— 它的 [CASE] 行记失败。以前这里借一条虚构用例的身份
    (`<模块>.environment_boundary`) 承载这一条判决：那个名字不在收集名单里，于是按名字查判决的
    那一层（一条用例一行的 [CASE] 行、[RUN] 的五个计数）把它当作「没有判决的用例 = 通过」，
    一条真的失败从账上消失、只留在转录里。边界按用例算之后这件事在结构上不会发生：被判的就是
    `result.failures` 里的那条真用例，它的名字就是收集名单里的名字。

    标签给的是模块名（判词要点得到是哪个模块改的），用例名在 [FAIL] 行上。
    """

    def __init__(self, case, label):
        super().__init__([case])
        self.case = case
        self.label = label

    def run(self, result, debug=False):
        before = dict(os.environ)
        super().run(result, debug)
        changed = environment_delta(before, dict(os.environ))
        if changed:
            try:
                raise AssertionError(environment_boundary_reason(self.label, changed))
            except AssertionError:
                result.addFailure(self.case, sys.exc_info())


class TimedTextResult(unittest.TextTestResult):
    """除了 unittest 本来给的东西，再记下**每一条用例的耗时**。

    结果文件今天答不了「这次哪 10 条用例最慢」，因为逐用例耗时哪儿都没有：unittest 的 verbose
    行只有用例名（还重复三遍）与 `... ok`。这里在 `startTest` / `stopTest` 之间掐表，于是
    「一条用例一行 + 稳定前缀 + 带耗时」有了一个真的来源 —— 不是从模块耗时里摊出来的。

    **跳过也要掐**：skip 是一条用例，它同样花掉的那点时间属于它。

    它还守着第三种结局（票 load/14）：`NotJudged` 单独收进 `self.not_judged` —— 它**不是**一条
    失败（不许进 failures / errors，否则「这一次判不了」会变成「判定为否」），也不是跳过（skip 不进
    任何"没有判定"的账）。逐条判决的去处只有这四处，全都从这一层分出去。
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.case_times = {}
        self.order = []
        self.not_judged = []
        self._started = None

    def startTest(self, test):
        self._started = time.time()
        name = case_name(test)
        if name not in self.case_times:
            self.order.append(name)
        super().startTest(test)

    def stopTest(self, test):
        if self._started is not None:
            self.case_times[case_name(test)] = time.time() - self._started
        self._started = None
        super().stopTest(test)

    def addError(self, test, err):
        """一个**未判定**不许落进"出错"那一格：它是这一格自己的结局，先在这里分开（见 NotJudged）。"""
        if isinstance(err[1], NotJudged):
            self.not_judged.append((test, err[1]))
            return
        super().addError(test, err)

    def addSubTest(self, test, subtest, err):
        """子测试那一层同一个形状：一条子测试说"这一次判不了"时，收进来的就是**那条子测试**。

        （判决归外层用例，由 run_all_worker.verdict_records 按名字并回去 —— 与失败 / 跳过同一条路。）
        """
        if err is not None and isinstance(err[1], NotJudged):
            self.not_judged.append((subtest, err[1]))
            return
        super().addSubTest(test, subtest, err)

    def elapsed_of(self, name):
        return self.case_times.get(name)


def first_case(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            found = first_case(item)
            if found is not None:
                return found
        else:
            return item
    return None


def module_label(suite):
    case = first_case(suite)
    if case is None:
        return str(suite)
    return getattr(type(case), "__module__", None) or str(case)


def guarded_suite(suite):
    """每条用例自己一层环境边界（判决于是落在它身上），类与方法的分组不参与这件事。"""
    guarded = []
    for group in suite:
        cases = iter_cases(group) if isinstance(group, unittest.TestSuite) else [group]
        for case in cases:
            guarded.append(EnvironmentBoundarySuite(case, module_label([case])))
    return unittest.TestSuite(guarded)


# ==================================== 档：快档默认，全量档显式声明 ====================================

#: 快档**不收集**的模块：模块名 -> 为什么它不能进快档。默认一切在快档，重的被点名移出；
#: 理由非空 + 模块真实存在由 registry_problems() 钉住。
FULL_TIER_ONLY = {
    "test_63_export_baked_vmd": "per-frame export of the baked motion: GUI cold starts x frame count, this one module puts the critical path of the whole run into the minutes",
    "test_68_export_progress": "export progress and responsiveness: it needs one long export really finished, with progress sampled point by point",
    "test_70_atomic_bake_products": "atomic write of bake products: it needs one real bake (including the mid-way failure path) before it can judge anything",
    "test_86_deterministic_relink": "really link the same target twice: a cold build of the probe + a relink after deleting only the exe (each one contains a full"
        " link.exe, minutes each); the cheap half of the shape is in test_85_link_determinism_flag.py",
    # ---- 便携包（发布时才有意义）----------------------------------------------------------
    "test_03_qt_whitelist": "reconciles the Qt files in the package against the windeployqt candidates: the evidence is the packaged artifact, which only matters at release time",
    "test_04_crt_app_local": "the package may hold exactly one vcruntime: the evidence is the packaged artifact, same family as the one above",
    "test_06_portable_package": "whole-package acceptance: unpack, manifest, run the exe inside the package -- this one is part of the release action",
    "test_69_strings_point_at_real_things": "the things the box names really are in the package: the evidence is the packaged artifact",
    "test_84b_packaged_api_doc": "the Python API document in the package and the whitelist of the text shipped with it: the evidence is the packaged artifact (and the exe inside it has to be run once)",
    # ---- 真窗口里跑长脚本的那几个（窗口路径里最贵的一档）----------------------------------
    "test_60_file_actions": "file actions in a real window: import/export/save-load project, each one cold starts a window and then drives a string of ops",
    "test_61_outliner_and_properties": "the window path of the outliner and the properties panel: same, one window cold start per case",
    "test_62_viewport_timeline_binding": "the window path of the viewport/timeline binding: same, one window cold start per case",
    "test_65_physics_in_the_window": "physics in a real window: one case has to drive a string of ops before it can judge anything, one of the most expensive window paths",
    "test_66_viewport_navigation": "the window path of viewport navigation: same, one window cold start per case",
    # ---- 一条 >120 s 的活（那条约 4 分钟；它开在哪台宿主上是另一处的事实，见宿主分布那两张表）----
    "test_101_the_queued_request_gets_its_answer": "a request that really runs 220 s while a second request queues behind it: it has"
        " to be judged by the port's own queue.waited_ms being greater than 120000, and that whole scenario takes about four minutes --"
        " the 120.0 s at which the environment tears down a half-closed idle connection has to fall inside it (ADR-0034)",
    # ---- 需要打包产物的那几条（它要读包里的东西，所以它一在快档，整跑就得先打一次包）--------
    "test_93_control_port_notices_in_the_package": "the control-port section of the README inside the package against the notice ids the criteria declare (the"
        " section is generated from the packaged UI catalog): the evidence is the **packaged artifact**; in the fast tier it would make the whole run package first and build the portable binary first, every single time, "
        "while this one judges the release artifact, so it goes into the full tier together with the other packaging criteria",
    "test_15_packaged_acceptance_extended": "the faces of package acceptance: the window path of the new entry name, the document inside the package and that exe's exit codes, "
        "reconciled both ways, a control port that really connects in a sanitized environment, and an agent that drives that same window through the package's own mcp shims in one too "
        "(each one starts the exe inside the package, the most expensive tier); "
        "the evidence is the **packaged artifact**, so it goes into the full tier together with the other packaging criteria",
}

#: 自检档**只收集**的模块：模块名 -> 它判什么 + 为什么贵。被测对象是**仓库里非产品的那一半**
#: （测试机器 + 读数机器：runner、mise 入口点、bench 的机器面），不是产品；它们**既不进快档
#: 也不进全量档**（三档集合并集恰好覆盖 tests/test_*.py，双向判）。每条的模块真实存在、
#: 理由非空由 registry_problems() 钉住
#: （它跟着 TIER_SCOPE 走，本表进了 TIER_SCOPE 就自动被覆盖）；「哪些模块算自检」另由模块
#: 源码里那句 SELF-TEST-MODULE: 标记自报，与本表**双向**判（漏登记 / 多登记 / 被测入口为空
#: 都红并点名，见 self_test_registry_problems()）。
SELF_TEST_ONLY = {
    "test_run_all_blocks": "tests/run_all.py's own block mechanism: the adversarial half of ADR-0027 -- 31 criteria that each really run the"
        " whole runner on a fake repo (bad declarations, drift, crash / stall inside one block, cross-block budget); measured at -j 8 on"
        " 2026-10-05 it held the critical path (188.2 s / 189.6 s with it in the fast tier vs 152.2 s / 150.9 s without). The happy path"
        " stays judged in the fast tier by the modules that really declare blocks",
    "test_run_all_cold_start_budget": "tests/run_all.py's window cold-start budget: the count is really counted in the worker (on the"
        " subprocess.Popen seam) and compared against the table, so judging it needs real window processes (mmdm_gui.exe) launched and"
        " counted -- and the budget table itself is two-way judged",
    "test_run_all_foreign_binary": "tests/run_all.py's foreign-binary watch: a module that executes a binary which is not a target of this"
        " configuration has its verdict voided, so judging it needs a leftover exe from another configuration and real runs that execute it",
    "test_run_all_lock": "tests/run_all.py's whole-run lock: two whole runs in one checkout share build/test-tmp/<module>/, so judging the"
        " lock needs a second whole run started (and not finished) in the same checkout",
    "test_run_all_parallel": "tests/run_all.py's parallelism: the same batch of cases has to really run twice (j=1 and j=N) and be compared"
        " case by case before anything can be compared",
    "test_run_all_perf": "tests/run_all.py's PERF channel: blocks over the target duration are only recorded when they really exceed it, so"
        " judging the channel needs blocks that really run long (the target is overridable by an env knob so the criterion does not have to"
        " sleep for real)",
    "test_run_all_prestage": "tests/run_all.py's shared packaging prestage: the package is built exactly once and the consumers only read it,"
        " so judging it needs a real pack (mise run pack, minutes)",
    "test_run_all_result_file": "tests/run_all.py's result file shape: one line per case with a stable prefix and a really measured elapsed,"
        " plus a machine-readable twin from the same recorder -- each criterion really runs the whole runner on a fake repo and reads the"
        " file it wrote",
    "test_run_all_skip_path": "tests/run_all.py's skip contract: a missing thing has to skip loudly with every path it searched and the"
        " fetch-back command, so judging it needs a real checkout with a missing portable build (and a nested runner in the same checkout"
        " for the skip-path family)",
    "test_run_all_stale_guard": "tests/run_all.py's stale-binary guard: it has to walk the build graph (ninja -t inputs + -t deps, thousands"
        " of nodes) before it can judge anything",
    "test_run_all_stall": "tests/run_all.py's stall detector -- the **only** anti-hang bound left: the timer's reset condition (a new"
        " block start, and nothing else) and the trip (nothing started for 360 s => every block still running is killed and every case in"
        " those blocks is undetermined) are judged with a clock the criterion supplies itself, so this criterion reads no time and waits"
        " for no 360 s; on top of that one control arm really runs the whole runner on a fake repo (16 declared blocks at -j 4) to show"
        " the bound does not misfire on an ordinary split run. It judges the repository's non-product half (the runner itself), so it"
        " belongs to the self-test tier",
    "test_run_all_subtree": "tests/run_all.py's block subtree: a killed run has to take the windows it started with it (they hold"
        " build/mmdm_gui.exe open, so the next mise run build dies with LNK1104, and a window nobody meant to run can stand in"
        " the way of a criterion). Judging it needs a real window process started by a block, a real whole run killed, and the"
        " process table looked at afterwards -- and the criterion reads no time, sets no bound and does not retry: a survivor"
        " says so itself through the pipe the run handed down to its blocks, and a collected subtree is what turns that pipe"
        " silent. It judges the repository's non-product half (the runner itself), so it belongs to the self-test tier",
    "test_run_all_tiers": "tests/run_all.py's own tier registry and the scope it reports: same family as the stale guard -- it really runs"
        " the whole runner on fake repos and on the real one (--list), and the registry is two-way judged against the markers in the module"
        " sources",
    "test_tools_mise_build": "mise run build's own contract: really run that entry point on a fake repo (one configure failure path and one"
        " build failure path); build-system changes are deliberate and low frequency, so they do not belong in the default pre-commit action",
    "test_tools_mise_test": "mise run test's own contract and its tier orchestration: really run the whole run on a fake repo, judging the"
        " runner's orchestration and its self-reported scope",
    "test_scratch_files_have_one_root": "the test tree's own landing discipline: the temp root (build/test-tmp) has exactly one"
        " implementation and not one case lands a scratch name at the root of a build tree. It judges the **test machine** (not the"
        " product): every rule is broken on purpose in a copy of the surface (a second spelling of the root, a stray landing, a"
        " rotten exemption / build tree probe), and the full verdict needs one AST pass over tests/ + tools/ + mise-tasks/",
    "test_sha256_guard_runs_in_self_test": "the guard that keeps sha256 to one implementation (tools/hashing.py) really running on this tree: the verdict has to be rc=0 on the tree the runner collects, that verdict has to report its own scan surface and the exemptions it registers, and every rule it has -- an unregistered bare call, a registered count that no longer matches in either direction, a registered file that is gone -- has to be shown red on a copy. It judges the **test machine** (the non-product half: tools/ + tests/ + scripts/, the files on disk), so it belongs to the self-test tier and not to the fast one: its whole verdict is a real run of that guard over the test tree itself",
    "test_run_all_bench_machine_face": "bench's own machine face (bench is the readings machine: the other half of the repository's non-product side): the bench entry point's CLI and its exit-code segment, the bench runner's CLI, the two result files one run leaves, and the collection really being two items that did not run in parallel -- the two seams are the bench entry point and the bench runner CLI, and every criterion really runs the runner on a fake bench tree",
    "test_71_environment_boundary": "tests/run_all.py's worker environment boundary: a case that changes the environment must restore it, so"
        " judging it needs real runs that change the environment inside a worker and the boundary check that catches it",
    "test_readings_report": "the reader of the result files (tools/test_readings.py): every event is judged on fixtures this module builds"
        " itself -- an unknown kind that must survive the read, a truncated twin that may not be called green, a dead 0-case rc=1 block"
        " (shape facts only, never a flaky ruling), the header cell the writer retired, the compare contract that decides on its own what is"
        " ignored, and two trees at two commits so that the commit can only come from the reading's own tree -- plus one real mise run"
        " readings shell arm and one read-only arm (the bytes of the reading do not change). It judges the repository's non-product half"
        " (the readings machine: result files as they are read back), so it belongs to the self-test tier and not to the fast one",
    "test_140_the_criteria_take_no_time": "the load-independent rule itself, judged on the source of the criteria half: no criterion in"
        " tests/*.py (minus the machine half, whose readings are measurements and never verdicts) may take time -- a clock, a sleep, or a"
        " duration handed to a timeout parameter -- and none may put an upper bound on a duration-shaped reading; a floor stays legal. It parses"
        " every module with ast and judges calls, assertions and the failure conditions that build a problem list -- a \"this reading is over"
        " the limit\" comparison counts wherever it is written -- so a fixture string or a payload script that spells a call is text and not a"
        " call (the two known traps); it carries a named exemption per site, reconciles its three registries two-way (a carve-out or an exemption"
        " that covers nothing any more is red), and falsifies every rule on a doctored module in a copy. It judges the **test machine** (the"
        " criteria half's own source, on disk), not the product, so it belongs to the self-test tier and not to the fast one",
    "test_run_all_not_judged": "the runner's own per-case 'I cannot judge this run' cell (ticket 14): a criterion that"
        " says NotJudged (the shared exception in tests/not_judged.py, which the machine half imports to catch it --"
        " criteria never import the machine half) has to land in its own cell: that one case is recorded as"
        " status=unknown carrying the criterion's whole sentence, the [RUN] five counts and cases= still close over"
        " that row, and the whole run ends **no verdict** (rc=3) through ticket 03's code table -- while a red on a"
        " case in the same run still counts as a product red (the exit may never eat a red), and a run where nobody"
        " says it stays green. It judges the repository's non-product half (the runner itself) and needs a fake repo"
        " plus a real whole run, so it belongs to the self-test tier and not to the fast one",
}

#: 需要打包产物的模块：整跑开始时打一次包，之后这些模块只读它（名单与 tests/ 下的调用点要对得上）。
PACKAGE_STAGE_CONSUMERS = {
    "test_03_qt_whitelist": "it reconciles the Qt files in the package against the windeployqt candidates",
    "test_93_control_port_notices_in_the_package": "it judges the control-port section of the README inside the package: the evidence is the "
        "**packaged artifact** (that section is rendered by the packaged binary's own --help)",
    "test_04_crt_app_local": "it judges that the package may hold exactly one vcruntime; the evidence is the packaged artifact",
    "test_06_portable_package": "it accepts the whole package: unpack, manifest, run the exe inside the package",
    "test_69_strings_point_at_real_things": "it judges that the things the box names really are in the package",
    "test_84b_packaged_api_doc": "the Python API document inside the package: it judges \"document == the packaged window program's --api-json\""
        "plus the two-way whitelist of the text shipped with it; the evidence is the packaged artifact (and the packaged exe has to run once)",
    "test_15_packaged_acceptance_extended": "the faces of package acceptance: the window path of the new entry name, the rendering in a sanitized environment using the packaged "
        "UI catalog, a control port that really connects in a sanitized environment, and an agent driving that window through the package's own mcp shims -- every one of them has to **start the packaged exe** (the evidence is the packaged artifact)",
}

TIER_FAST = "fast"
TIER_FULL = "full"
TIER_SELF = "self-test"

#: 「怎么跑到它」那一句里的命令（**唯一一份**；文档与判据引用的就是这几条）。
FAST_TIER_HINT = "mise run test"
FULL_TIER_HINT = "mise run test --tier full"
SELF_TIER_HINT = "mise run test --tier self-test"

#: 档的**声明**（唯一一份）。顺序 = 射程自报的顺序（fast → full → self-test）。
#: 每一项 = (档名, 这一档收集的**组**（组是表对象本身，不是表名字符串；REST_GROUP 是那个例外）, 跑到它的命令)。
#: REST_GROUP = 「不属于**任何**一张具名表里的那些模块」——只有写在某一档的组表里，那一档才收它们。
#: 三档因此是：快档 = rest、全量档 = rest + 重的、自检档 = 自检那一张表（**不收 rest**）。
#: 每一项写成**一行完整字面量**：假仓库夹具往这张表里插一个假档就靠替换这一整行（见判据）。
REST_GROUP = "rest"
TIER_SCOPE = (
    (TIER_FAST, (REST_GROUP,), FAST_TIER_HINT),
    (TIER_FULL, (REST_GROUP, FULL_TIER_ONLY), FULL_TIER_HINT),
    (TIER_SELF, (SELF_TEST_ONLY,), SELF_TIER_HINT),
)
TIERS = tuple(name for name, _tables, _hint in TIER_SCOPE)

#: 默认 pattern：用户没给 --pattern 时收集集由档位决定；显式写出这个串会被拒（见 whole_run
#: 开头那句判词，与入口点 mise-tasks/test.py 的 DEFAULT_PATTERN 两边不漂由判据钉住）。
DEFAULT_PATTERN = "test_*.py"

#: 一个 pattern 里可以写几个 glob，用这个分隔（并集）：`--pattern "a.py|b.py"`。docs/build/portable.md
#: 那条净化环境验收就是这么写的。拆分的**唯一实现**是 pattern_segments()。
PATTERN_SEPARATOR = "|"

#: 判词里点的那个例子（唯一一份）：比默认串窄一点点的写法。
NARROW_PATTERN_EXAMPLE = "test_run_all_*.py"


def pattern_segments(pattern):
    """一个 pattern 拆成它要收集的那些 glob：PATTERN_SEPARATOR 分隔的是并集（空段丢掉）。

    「怎么把一个 pattern 拆成若干 glob」只有这一份：module_names() 收集时读它，
    normalize_pattern() 归一化时也读它 —— 于是「一个 pattern = 一个 glob 并集」这件事从头到尾
    只有一种写法。
    """
    return [segment for segment in pattern.split(PATTERN_SEPARATOR) if segment]


def normalize_pattern(pattern):
    """用户敲的 pattern -> **真的拿去收集**的那一个（归一化的唯一实现，两侧入口点共用）。

    归一化只做一件事：**没写后缀的段把 `.py` 补上**。module_names()（glob）与 unittest 的 discover
    都只认 `.py`，所以 `--pattern test_84_api_json_exit` 以前会静默收集 0 个模块、rc 仍是 0
    —— 看起来像绿。补上之后它收集的就是 `--pattern test_84_api_json_exit.py` 那批模块。

    已经以 `.py` 结尾的段**逐字不动**（大小写也不管：Windows 的 glob 本来就不分大小写，写成
    `.PY` 的那种输入今天收得到东西，归一化不许把它变成别的串）。于是归一化对这类输入是恒等：
    收集集、打出来的 pattern、结果文件里那一格都不变。

    PATTERN_SEPARATOR 分出来的几段各自归一化后仍用同一个分隔符连回去（并集仍是并集）。
    None（用户没给 pattern）原样返回 None。
    """
    if pattern is None:
        return None
    return PATTERN_SEPARATOR.join(
        segment if segment.lower().endswith(".py") else segment + ".py"
        for segment in pattern_segments(pattern))


def default_pattern_verdict(given, normalized, checked_at):
    """显式写出默认那个 pattern 时的那三行判词（**唯一一份**）。

    两个入口点读同一份文案：tests/run_all.py（rc=2，任何模块跑之前）与 mise-tasks/test.py
    （rc=6，构建之前），只有第三行「在哪判」由调用点自己给 —— 两边各写一份判词，迟早会有一边
    悄悄改掉一半。

    given 是用户敲的那个串，normalized 是归一化之后真的会被收集的那一个：两者不同
    （`--pattern test_*`）时判词要说清「它为什么等于默认 pattern」，否则读的人只看到一句
    「默认 pattern」，看不出自己那个串哪里不对。
    """
    if given == normalized:
        first = ("--pattern %s is the default pattern: the collected set is decided by the tier"
                 " (fast / full / self-test), so writing it out would silently turn this run into"
                 " a run-everything" % given)
    else:
        first = ("--pattern %s normalizes to %s, which is the default pattern: the collected set is"
                 " decided by the tier (fast / full / self-test), so writing it out would silently"
                 " turn this run into a run-everything" % (given, normalized))
    return [first,
            "  to run a narrow set, write a narrower pattern (e.g. --pattern %s)"
            % NARROW_PATTERN_EXAMPLE,
            "  the pattern is checked here, %s" % checked_at]


DEFAULT_JOBS_CAP = 8

#: **整跑里唯一那道防卡死的界**：它判的是「整跑有没有在推进」—— 有没有**新块启动**，不是
#: 「这一块花了多久」。计时器只有一个，**任何一次新块启动都把它清零**（复位条件只有这一条：
#: 不向块询问、不读块写的产物、不到块级分计时器）；没有任何新块启动了这么久 ⇒ 杀掉当时所有
#: 还在运行的块，那些块整块记未判定。
#:
#: 它**取代**了那两条块级界（每块 1800 s 的 WORKER_TIMEOUT 与把声明问回来的 300 s）：那两条判的
#: 是「这块花了多久」，而机器一忙这个数就会变。整跑从此只剩这一道界，也不再按模块做第二张墙钟表。
#:
#: 为什么是 360 s（**实测锚**，不是估的）：最重的一块是窗口冷启预算表里最大的那一笔，按
#: test_87_gui_entries 的实测约 433 次窗口进程启动、每次约 143 ms ⇒ 约 62 s 的重活；360 s ≈ 5.8×
#: 那一笔（另按 ~80 次窗口启动的那一块算约 4.5×）。它只判「有没有新块启动」，所以并行带来的
#: 膨胀与它无关；外部程序的争夺它管不了（best effort）。
#:
#: 它像 PERF_TARGET_ENV 一样有**环境覆盖口子**（生效值回显在结果文件头的 stall-timeout 键）：
#: 自检档那条反证要把它调小才测得了「停滞被杀」，**不许**为了测它真等 360 s。写坏的值
#: （不是数 / ≤ 0）当作没给：口子坏掉不许把整跑带崩，也绝不许让它悄悄变成「永不触发」。
STALL_TIMEOUT_ENV = "MMDM_TEST_STALL_TIMEOUT"
STALL_TIMEOUT_SECONDS = 360.0


def stall_timeout():
    """停滞检测的**生效值**（秒）：环境覆盖口子给的值，否则是那个具名常量。"""
    try:
        given = float(os.environ.get(STALL_TIMEOUT_ENV, STALL_TIMEOUT_SECONDS))
    except (TypeError, ValueError):
        return float(STALL_TIMEOUT_SECONDS)
    return given if given > 0.0 else float(STALL_TIMEOUT_SECONDS)


def stall_timeout_text():
    """头部那个 stall-timeout 键的值：**生效值**，以及它从哪来（被口子改过就说清是谁改的）。"""
    override = os.environ.get(STALL_TIMEOUT_ENV)
    if override:
        return "%gs (overridden by $%s)" % (stall_timeout(), STALL_TIMEOUT_ENV)
    return "%gs" % stall_timeout()

#: 块的**目标时长**（秒，票 06）与它的**环境覆盖口子**（与 STALL_TIMEOUT_ENV 同类：判据要把它
#: 调小才测得了 PERF，**不许**为了测它真睡 30 秒）。生效值回显在结果文件头（perf-target 键）。
#:
#: 超目标的块在结果文件里出一行 [PERF]（**提示**：不改退出码、不改判决、不改冷启预算，也不给
#: 任何模块开口子）；stdout 只在既有的 [INFO] 行报数量 —— 明细不能上 stdout（有一条判据钉着
#: 「除汇总行外只允许 [FAIL] / [ERROR] / [UNKNOWN] 行」），而计数也进不了 [RESULT]：那一行必须
#: 与并行度逐字相同，而 PERF 的条数随负载浮动。
#:
#: 这个数只是**提示门槛**：选它的实测分布写在票 06 票面（快档 125 块里 4 块 ≥ 30s），docs 里
#: 不写秒数。
PERF_TARGET_ENV = "MMDM_TEST_PERF_TARGET"
PERF_TARGET_SECONDS = 30.0

#: **整跑自己的退出码表**（票 load/03）：一次整跑产出了什么，四选一。
#:
#: 它是**唯一一处实现**：入口点 mise-tasks/test.py 读的就是这几个名字（它把整跑自己的码映射到
#: 它那一层的码，两层各有各的编号空间）。为什么这四个形状必须分开：**「这一次没有判定」与
#: 「判定为否」是两件事**——读码的人不该为了分清它们去读完整份结果文件；一次拒跑（名单坏了 /
#: 陈旧二进制 / 锁被占 / 参数不对 / 默认 pattern）是第三种形状；全绿是第四种。
#:
#: 判「有没有判定」只看**五个计数**（[RUN] 那一行与 [CASE] 行同源的那一份账）：有 fail / error
#: ⇒ 产品被判为否（1）；没有 fail / error 而有 unknown ⇒ 这一次没产出判定（3）；都没有 ⇒ 绿（0）。
#: 一条 fail 都没有而只有未判定时**不许**借产品红那个码（那正是这一票要分开的两件事）。
#:
#: 「未判定」有两种来源，都是同一个形状、都走同一个码：**整块 / 整模块的结论作废**（worker 崩了、
#: 划分漂移、声明坏了、冷启超预算、被停滞检测杀掉）与**逐条用例自己说"这一次判不了"**（票 14：
#: 判据说 NotJudged，那一格记 unknown；那条信号的家在同层的 `not_judged.py`，这一份只是接住它）。
#: 后者的理由落在它自己那条 [CASE] 行上。
#:
#: 走 3 的那三条路都写下来，免得读的人以为漏了：①有未判定而没有 fail / error；②**问不到构建图**
#: （没证出来，见 run_all_graph.unproven 与 run_all.whole_run 里那一段）；③**打包前置阶段失败短路**
#: （一个模块都没跑，结果文件里那一格写的是事实 verdict = nothing-ran）。三条的形状是同一个
#: 「这一次没有判定」，所以同一个码；拒跑（2）是另一回事：那一跑**没有跑**它的对象。
RUN_EXIT_OK = 0
RUN_EXIT_PRODUCT_RED = 1
RUN_EXIT_REFUSED = 2
RUN_EXIT_NO_VERDICT = 3


FOREIGN_ENV = "MMDM_TEST_FOREIGN_BINARIES"
PACK_COMMAND_ENV = "MMDM_TEST_PACK"
PACKAGE_ZIP_ENV = "MMDM_TEST_PACKAGE_ZIP"
PACKAGE_STAGE_ENV = "MMDM_TEST_PACKAGE_STAGE"

#: 整跑锁（票 05）：同一 checkout 里两份整跑共用 `build/test-tmp/<module>/`，实测第二份会把第一份
#: 的产物删掉（一条判据假红 + 冷启计数少一次）。锁住在临时目录里，所以**每个 checkout 一把**：
#: 跨 worktree 各自的 build 目录互不影响（那不是这把锁要管的事）。
RUN_LOCK_PATH = os.path.join(tmp_root.TEST_TMP, "run-all.lock")
#: 持锁者把自己那把锁的 token 写进**自己的 os.environ**，子进程按例继承 —— 于是「我是持锁者的
#: 后代」这件事有了一个不依赖进程拓扑、也不依赖 pid 的判法（见 RunLock 的注释）。
RUN_LOCK_ENV = "MMDM_TEST_RUN_LOCK"

RESULTS_DIRNAME = os.path.join("build", "test-results")
STAGE_MARK = "[STAGE]"

#: 「怎么比两趟」是**一份声明**（头部那一格 compare 的内容）：哪几样不比、等价是什么意思。
#: 头部那一格是它的渲染（机读那份是这一份 JSON，人读那份是同一份声明渲染出来的那一句，就在 note 键里），
#: 而读数解析器（tools/test_readings.py 的 compare）读的也是**这一格**：忽略哪些字段于是只有一处来源 ——
#: 这句话改一个字，两边要么跟着变，要么当场把读不懂的那些键报出来（不猜、也不静默丢掉）。
#: 值的形状：**一行** JSON（两种孪生逐字相同），键见下一段与 compare_note()。
COMPARE_CONTRACT = {
    "format": "mmdm-compare/1",
    "ignore": {
        #   整段头部不比：它记的是「这一趟什么样子」，两趟本来就不一样（时间戳、exe 的 mtime）。
        "header": True,
        #   哪几种记录行上的 elapsed 不比（值是人读那份的行标记对应的 kind 名）。
        "elapsed": ["run", "block", "case"],
        #   [BLOCK] 整行不比（pid 与耗时随调度变），跳过普查那几行、与转录里 "Ran N tests" 那几行同理。
        "block_rows": True,
        "skip_census_lines": True,
        "ran_lines": True,
    },
    "equivalent": {"how": "line-for-line equivalent", "order": "sorted by module name"},
}

#: 声明里那几种记录的名字 -> 人读那份的行标记（只用来渲染那句人话；读者自己另有一张 kind 表）。
COMPARE_MARKS = {"run": "RUN", "block": "BLOCK", "case": "CASE"}


def compare_note(contract=None, equivalent=None):
    """那份声明渲染成**人读的那一句**（头部那一格里的 note 键就是它）。

    渲染而不是另写一句：这句话在写入端只有这一份，改声明不可能忘了改这句人话。
    """
    contract = COMPARE_CONTRACT if contract is None else contract
    ignore = contract.get("ignore") or {}
    clauses = []
    if ignore.get("header"):
        clauses.append("the [HEADER] section")
    if ignore.get("elapsed"):
        clauses.append("the elapsed fields on the %s lines"
                       % " / ".join("[%s]" % COMPARE_MARKS.get(kind, str(kind).upper())
                                    for kind in ignore["elapsed"]))
    marks = (["BLOCK"] if ignore.get("block_rows") else []) + \
            (["SKIP-CENSUS"] if ignore.get("skip_census_lines") else [])
    if marks:
        clauses.append("each module's %s lines" % " / ".join("[%s]" % mark for mark in marks))
    if ignore.get("ran_lines"):
        clauses.append('the "Ran N tests in ...s" lines inside the module transcripts')
    if not clauses:
        return "nothing is ignored: the two result files have to match line for line"
    if len(clauses) == 1:
        apart = clauses[0]
    else:
        apart = ", ".join(clauses[:-1]) + ", and " + clauses[-1]
    if equivalent is None:
        clause = contract.get("equivalent") or {}
        equivalent = clause.get("how") or "equivalent"
        if clause.get("order"):
            equivalent += " once " + str(clause["order"])
    return "apart from %s, the two result files are %s" % (apart, equivalent)


def compare_cell(contract=None):
    """头部那一格 compare 的值：一份**一行 JSON**（人读那份里也是这一行字）。

    两种孪生逐字相同（记录器一个 record() 渲染两次那条纪律），所以这一格不进任何归一化：
    值里不含 " = "，人读那份按 key = value 切它时不会切错 —— 这一条由判据当场判。
    """
    contract = COMPARE_CONTRACT if contract is None else contract
    body = dict(contract)
    body["note"] = compare_note(contract)
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"))


COMPARE_NOTE = compare_note(COMPARE_CONTRACT)
COMPARE_CELL = compare_cell(COMPARE_CONTRACT)

#: 整跑自己那份**现场**的落点：唯一那个 scratch 根下的一个子目录（`<repo>/build/test-tmp/run-all/`）。
#:
#: 一块**死掉**时（非零退出 / 被杀 / 连用例清单都没交回来）整跑手上剩下的东西只有这一块自己写下的
#: 两份：机器可读的现场（JSON，**边跑边重写**，于是父进程读到的是它最后写下的那一份）与人读的转录
#: （文本，**写一次落一次盘**，于是硬杀也留得下）。以前这两样落在 `tempfile.mkdtemp()` 里、整跑结束
#: 时在 finally 里被删掉 —— 「块怎么死的」在结果文件之外无迹可寻，人只剩重跑一条路。
#:
#: 落点与既有那条纪律一致：scratch 只有 `build/test-tmp/` 一个根（`tests/tmp_root.py` 是它唯一的
#: 实现），这个子目录由 `mise run clean` 一起收走，谁也不在整跑结束时删它。
SCENE_DIRNAME = "run-all"

#: 现场文件名里不许出现的字符（块名由声明作者写，什么都可能写进去，而它要落到文件名上）。
SCENE_NAME_UNSAFE = re.compile(r"[^0-9A-Za-z_.-]")


def scene_token(text):
    """一个能落到文件名上的令牌：洗掉路径分隔符之类的东西。

    洗字符只影响**文件名**：结果文件里那一行的 module= / block=、[BLOCK-DEATH] 上的 block= 照旧是
    它本来的名字。
    """
    return SCENE_NAME_UNSAFE.sub("_", str(text or "")) or "_"


def scene_dir():
    """整跑那份现场的目录（唯一那个 scratch 根下的一个子目录）。只算路径，不建目录。"""
    return tmp_root.tmp_dir(SCENE_DIRNAME)


def transcript_of(scene_path):
    """一块的转录落点：与现场同一个目录、同一个主干，只换后缀。

    父进程把 `--_report` 交给块，块自己用它推出转录落在哪 —— 「转录在哪」于是只有**一处**拼法，
    父子两边不会各猜一个。
    """
    return os.path.splitext(scene_path)[0] + ".transcript.txt"


def block_scene_paths(index, module, block):
    """一块自己的两个落点：机器可读的现场（JSON）与人读的转录（文本）。

    序号（这一块在整跑里的派发次序）进名字：同一个模块的两块因此不会撞 —— 它们共用一个
    `build/test-tmp/<模块>/`，而两块是**同时**在跑的（ADR-0027）。
    """
    scene = os.path.join(scene_dir(), "%03d-%s-%s.json"
                         % (index, scene_token(module), scene_token(block)))
    return scene, transcript_of(scene)


def clear_block_scene(scene_path):
    """把这一块的那两个落点**清空**（派发之前由父进程做一次）。

    为什么非清不可：文件名由「序号 + 模块 + 块名」定，同一个 checkout 里连着跑两趟就会撞上同一个
    名字。上一趟留下的转录要是还在，这一趟一个**死在写下任何东西之前**的块就会被指到**上一趟**那个
    文件上 —— 那正是「现场」最不该有的坏法（指针撒谎）。整跑锁保证同一个 checkout 一次只有一趟跑，
    所以派发时清空是安全的；清完之后这两个文件归这一块自己所有。
    """
    for path in (scene_path, transcript_of(scene_path)):
        try:
            os.remove(path)
        except OSError:
            pass


#: 捕获到的输出留在结果文件里的**尾部**（行数 / 单行化之后的字符数）：一块死掉时最有用的就是末尾
#: 那几行（异常头与那一句判词），全文在块自己的转录里。
OUTPUT_TAIL_LINES = 20
OUTPUT_TAIL_CHARS = 1200
#: 死掉的那一块的**转录尾部**留在结果文件里的限度（行数 / 字符数）：全文在 transcript= 那个路径上。
DEAD_TRANSCRIPT_LINES = 60
DEAD_TRANSCRIPT_CHARS = 8000
#: **每一块**的转录尾巴留在块记录里的限度（同一个「读不到就是没有这一份」的口径）。
#: 人读那份旁边就有整块转录，机读那份只有这一小截 —— 它要答的是「红的时候那块最后说了什么」，
#: 不是全文：所以它比死块那一份更短（一份读数几十块，每块几百字节是白付的边界）。
BLOCK_LOG_TAIL_LINES = 12
BLOCK_LOG_TAIL_CHARS = 600


def tail_lines(text, lines=OUTPUT_TAIL_LINES):
    """一份文本的**尾部**：最后几行（末尾的空行去掉，中间的空行留着）。"""
    kept = (text or "").replace("\r\n", "\n").replace("\r", "\n").splitlines()
    while kept and not kept[-1].strip():
        kept.pop()
    return kept[-max(1, int(lines)):]


def squash_lines(lines, chars=OUTPUT_TAIL_CHARS):
    """尾部那几行**单行化**：结果文件里每一段都要一行读得完（换行会把它切成两半）。

    空白一律压成一个空格；超长时留**末尾**那一段（这是一个尾部，要读的字在最后）。
    """
    flat = " ".join(" ".join((line or "").split()) for line in lines).strip()
    if len(flat) > chars:
        return "..." + flat[-chars:]
    return flat


def read_tail(path, lines=DEAD_TRANSCRIPT_LINES, chars=DEAD_TRANSCRIPT_CHARS):
    """读一份文本的**尾部**（整跑只在块**死掉**之后读它自己写下的转录）。

    读不到（没建 / 权限 / 别的）就是「没有这一份」—— 这只是现场少一块，**不是判决**，所以按空
    处理，绝不抛：一个查现场的读法不许把整跑带崩。
    """
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError:
        return []
    kept = tail_lines(text, lines)
    while len(kept) > 1 and len("".join(kept)) > max(1, int(chars)):
        kept.pop(0)
    return kept


#: 窗口冷启**预算**：模块名 -> (这个模块允许起几次窗口进程, 为什么是这个数)。
#:
#: 一次「窗口调用」= 一次窗口二进制（mmdm_gui.exe）的进程启动。它不是按耗时估的：worker 进程
#: 里数的是**真的** launch 次数（数 launch 的那个钩子就在窗口二进制被 spawn 的那条缝上），
#: 父进程拿这个数与这里的预算比。超过 ⇒ **这个模块的结论作废**（记未判定，点名模块与两个数）。
#: 名单的完整性由 registry_problems() 钉住（模块真实存在 + 预算与理由都非空）。
#:
#: 为什么要有预算：争用来自反复起**短命窗口进程**（进程创建 + 映像加载），不是 CPU 核数。
#: 「一次窗口调用跑一串 op，断言读那一串的逐 op 读数」是省掉它的办法，而判据就是这张表 ——
#: 把某个模块改回「每条断言起一次窗口」，它自己的那笔账立刻超过预算 ⇒ 整跑红并点名它。
WINDOW_COLD_START_BUDGETS = {
    "test_13_gui_shell": (7, "smoke plus five entry points, one each: version / smoke / screenshot / python script; byte-identical command lines share one launch"),
    "test_14_viewport": (13, "the viewport family's **window** half: the pixel and RHI readings (viewport_render draws a frame and writes a PNG, rhi_probe asks this machine's backend, --screenshot, --smoke-test) and those two entries' own --help renders. 12 is what the worker's own counter reads: the data-path reading (viewport_dump) is an operator of the command line program, so it assembles the same bytes with no widget attached and costs no window at all (mmdm.exe does not link Qt)"),
    "test_15_timeline": (14, "the timeline's **window** half: the panel probe rows and the real-window runs, and byte-identical commands share one window. 14 is what the worker's own counter reads: the timeline reading (timeline_dump) and its named refusals answer on the command line program as an operator there, so they cost no window at all"),
    "test_16_selection": (32, "the selection / gizmo family: one window per family runs that family's whole string of ops, read back op by op; the gizmo export does not share. 32 is what the worker's own counter reads: what is left is the live-widget arms of the two mouse entries, those two entries' own --help renders, the duplicate-parameter family loop and the smoke arm; the gizmo reading itself (gizmo_dump: the pick family, the op grammar, the refusals) is an operator of the command line program and costs no window at all"),
    "test_18_keyframing_loop": (7, "the keyframing loop: the same op string shares one window. 7 is what the worker's own counter reads: what is left really draws (the gizmo_window arms and their PNGs, the two refusals of the real-window entry and the smoke arm); the gizmo reading and the viewport bytes are read from the command line program's operators, which cost no window at all"),
    "test_28_gui_screenshot": (28, "the screenshot family: one window each for size / font catalogue / written product (each run needs a **new** image), plus the screenshot operator that writes the window: one real-window run (the window geometry and the pixels are read together) and one headless run (the refusal)"),
    "test_33_write_back": (1, "the write-back family: ONE window, and it is the probe entry's own contract"
        " (gizmo_probe refuses a data-path op by name and names gizmo_dump). 1 is what the worker's own counter"
        " reads after ticket 05 moved the gizmo_dump runs of the same family to the operator face, which costs"
        " no window at all (22 before)"),
    "test_34_session_camera": (1, "session camera: one window reads a string of ops (the smoke arm). 1 is what the worker's own counter reads with all three halves of this family on the operator face: 17 before ticket 04 took the timeline ones, 5 after it, 3 after ticket 06 took the viewport ones, 1 after ticket 05 took the gizmo ones"),
    "test_36_session_honesty": (2, "session self-report: the probe arms with real fixtures get one each, and what is left is the live panel (the two timeline_probe runs). 2 is what the worker's own counter reads after ticket 05 moved the gizmo dump of the family to the operator face (4 after ticket 04 took the timeline ones, 11 before that)"),
    "test_59_window_wiring": (25, "the window-wiring family: one window per family drives a string of ops and reads them op by op (the runs with real fixtures do not share); 'the row really lands on the operator' is read on a window with NO session (the operator's own refusal, versus the silent fall-through a direct session call would give). The project file the open-project action needs is built by the command line program's reading, which costs no window"),
    "test_64_window_input_parity": (17, "input parity: one window per family drives a string of ops (what a live window does with mouse and keyboard input). The pixel each family picks on comes from the command line program's gizmo reading (an operator there: the same hit geometry, no window)"),
    "test_67_help_is_visible": (15, "help visibility: byte-identical commands share one window"),
    "test_77_world_advance": (2, "the world-advance readings: two window_probe runs, one per profile (stable / none); the rest of that family is read off those two runs"),
    "test_82_i18n_catalog": (19, "the text catalog: one window per language reads a string of ops"),
    "test_87_gui_entries": (107, "the entry face of that window program: its entry list, the parameter table each of"
        " those 12 entries renders, the visibility partition, whether the internal entries stay callable, whether an"
        " entry refuses a name it does not declare, and whether the names its help starts a line with are the ones"
        " it declares -- every reading is one run of that program. 107 is what the worker's own counter reads for"
        " the module's four declared blocks (block by block, with the launch counter on: refusals 24 +"
        " declared-runs 10 + real-window-no-products 2 + everything-else 71). Ticket 02 changed the shape of the two"
        " costliest families (a criterion change, not a refactor): the refusals family used to start one process per"
        " (entry x name any entry declares) -- 433 launches, quadratic in the size of the product -- and is now two"
        " probes per entry (one name another entry or one of the old spellings owns, one invented name), 12 x 2 = 24;"
        " and the --help <entry> renders are memoised per stage inside the process: 13 renders (one first stage + one"
        " per entry) instead of one process per call site. Ticket 07 merged tests/test_90_help_matches_the_binary into"
        " this module -- the two judged the same subject (what that program declares and what it prints) -- and in ONE"
        " block the 13 stage renders the help half needs are the same command lines the entry half renders. What"
        " ticket 07 changed in the criteria themselves: the help-vs-declaration difference is read off the names the"
        " help starts a line with (both directions, extra and missing both named) with a constructed non-zero site as"
        " its counter-proof; 'every declared name is really taken' is one probe per entry carrying every declared"
        " name plus a control name; and 'does this parameter take a value' comes from the declaration's own"
        " takes_value cell instead of a hand-copied list of flags. The three readings that left this program"
        " (timeline_dump / viewport_dump / gizmo_dump) are operators of the command line program now: they cost this"
        " row no window at all, and their own parameter tables are read there"),
    "test_88_viewport_entries": (17, "the entry points of the viewport family: the pixel and RHI readings (viewport_render's PNG, rhi_probe's backend) and those two entries' own --help renders. 17 is what the worker's own counter reads: the data-path reading (viewport_dump) is an operator of the command line program, so its parameter table, its named refusals and the bytes it writes are all read there and cost no window"),
    "test_124_session_actions_are_operators": (2, "the session actions as operators: one window for the script entry (the mmdm module builds the interaction context out of that session binding) and one offscreen control port that answers run_operator for a session action, refuses the two window actions by name, and answers the execute path"),
    "test_126_the_account_and_the_front_end_record": (2, "the two accounts: ONE window probe drives a string of"
        " ops (the session-semantic triggers, the window's own ones, and one refused one) and reads each op's"
        " account/record deltas, the summary counts and the status bar cell off that single run; ONE offscreen"
        " control port answers run_script (the account's slice in the run answer, and the count cell read through"
        " the state operator) and one run_operator for that count. Every counter-proof of this module is"
        " arithmetic over those readings and starts no window at all"),
    "test_127_the_answer_says_it_refused": (4, "the answer's refusal cell: four launches, and no two of them"
        " can share a window. ONE offscreen control port reads the whole string (a script opens the session,"
        " the same five refusals run on the operator face and on the old face, the port's run_operator"
        " answers are read cell by cell, and the same launch answers the judgement arm too). The two"
        " counter-proof arms each need a window of their own because $MMDM_OPERATOR_ANSWER_REFUSAL is read"
        " once when the process starts: 'drop' folds that cell away (the shape before this ticket) and"
        " 'force' dresses a judgement up as a refusal, and neither value can ride along with the control"
        " arm's launch. The fourth is the script entry, which reads the **process code** of a run whose"
        " refusal escaped (that entry is a process of its own and its code cannot be read off the port's"
        " window). Those four launches are the whole module now: the command-line readings of the same cell"
        " (rc=1 for a judgement, rc=2 for the injected refusal, and which stream the line goes to) start no"
        " window at all -- mmdm.exe does not link Qt -- and they have moved to"
        " tests/test_141_the_command_line_declares_its_answers.py"),
    "test_134_the_port_declares_what_this_host_serves": (2, "what a host serves is declared by that host's"
        " own side: two launches, and neither can share the other's window. ONE is the window program's"
        " machine-readable exit (mmdm_gui --api-json) -- it builds no window, but it is one start of that"
        " exe, and it is the only place the second table (the interface layer's half) can be read from."
        " The other ONE is an offscreen window with its control port: the status answer of a host that has"
        " that layer, the three on-demand requests answering with their own blocks, and an ordinary answer"
        " carrying none of them. Those two launches are the whole module now: the arm that ran on the other"
        " host (a background host built by mmdm.exe, which does not link Qt) and the command line's own exit"
        " have moved to tests/test_141_a_run_keeps_no_window.py"),
    "test_135_the_windowless_host_edits": (1, "the named refusal on a host that has no window is worded"
        " word for word the same on a host that has one: ONE offscreen window with its control port is the"
        " whole module now -- that one launch reads the same refusal on the port path and on the python"
        " export path, and that the row which only needs the session still runs on both hosts. The arm that"
        " ran the whole chain (load, scrub, edit, undo, export) on ONE background host is mmdm.exe, which"
        " does not link Qt and cost no window cold start at all; it has moved to"
        " tests/test_141_a_run_keeps_no_window.py, and what is read there is that the very same"
        " refusal is worded word for word the same on the host that does have a window layer (through the"
        " port path and through the python export path inside that one process), and that the row which"
        " only needs the session still runs on both hosts"),
    "test_138_run_script_really_runs_on_a_windowless_host": (1, "one script, two hosts: the whole point is"
        " that the SAME script request answers on a host that has no window layer and on one that has it."
        " The first host is a background host (mmdm.exe --session start), which costs no window cold start"
        " at all -- and it is where this ticket's own readings live (the script really running and driving"
        " that host's session, the one capability refusing by name while the request itself runs, and the"
        " kill that ends a run-away script). The ONE launch is an offscreen window with its control port,"
        " and it cannot share anything with the background host: 'the two answers are the same byte for"
        " byte outside the process cells' has to be read from two processes, so a second host is the"
        " minimum (a fresh launch would be yet another host, not the same one)"),
    "test_129_one_name_two_paths": (4, "one name with two paths: the four launches cannot share a window."
        " ONE script entry runs both faces of that name in the same session (the bytes they write, the"
        " refused switches of the other path, the shape switch's two values, the pin's three values, and"
        " one answer per path so the data half of each can be read), which is why the window is where the"
        " whole string lives. ONE more script entry carries the pin's counter-proof switch"
        " ($MMDM_SESSION_MODEL_NAIL is read once when the process starts, so it cannot ride along with the"
        " control arm's launch). ONE window probe drives the console front end's own invoke. ONE offscreen"
        " control port answers run_operator on both paths. The headless path's readings (the recorded"
        " sha256 and the six refusals) start no window at all: mmdm.exe does not link Qt"),
    "test_132_typed_operator_parameters": (2, "the parameter type grid: ONE offscreen control port"
        " (the same ill-shaped value answered on both execution paths, the same value through the window's"
        " own script entry on that session, and the 'nothing was done' cells read before and after),"
        " plus ONE script entry whose refusal escapes (that entry is a process of its own: the escaped"
        " refusal's code is the process code and cannot be read off the port's window). Those two launches"
        " are the whole module now. Everything else this module used to read (the machine-readable exit,"
        " every operator's help, both command-line fronts, the Python face's own refusals and the one"
        " product all three faces have to agree on) started no window at all -- mmdm.exe does not link Qt --"
        " and has moved to tests/test_141_the_command_line_declares_its_answers.py"),
    "test_131_the_old_face_is_deleted": (3, "the old face is gone: three launches and no two of them can"
        " share a window. ONE script entry runs the probe (the module's own namespace, one refusal per name"
        " of the declaration table, then the operator face as the positive control), ONE window probe feeds"
        " the same probe to the console front end, and ONE offscreen control port runs it as a run_script."
        " Everything else starts no window at all: the machine-readable exit is read off --api-json, the"
        " help off --help, and the mcp side off the wrapper's own usage line plus two runs that never"
        " reach a port (both of those verbs are gone, so they are refused before any request is sent)"),
    "test_89_session_source_group": (35, "the session source parameter group on the window side: byte-identical commands share one window; the probes with real fixtures get one each. The three readings' own parameter tables (and their no---model verdicts) are read on the command line program's operators, which cost no window"),
    "test_130_quit_with_save_prompt": (9, "the quit prompt and the one built-in script both entrances use:"
        " eight mmdm_gui.exe launches, and no two of them can share a window. ONE window probe drives the whole"
        " menu path -- a clean quit (asked about nothing, with an answer queue that cannot answer anything),"
        " then the edit that makes the session dirty, then the three branches one after another (save: the script"
        " it lands on asks a path because the session has no landing place yet; discard; cancel), then the menu"
        " row of that same script (it asks for no path any more: the session has one), then a closing op that"
        " takes the last answer of the queue -- and every criterion of this module reads that ONE session's own"
        " readings (the save point moves forward on the load / on the successful save / on the edit, and the"
        " answer indices show which click asked and which did not; every one of them has to be the same session"
        " one step after another). TWO more launches are the window's close route: one window takes the cancel"
        " branch and then the discard branch (both go through a real Qt close event, and 'the window really"
        " closed' is a LIVE widget reading, so each close needs its own event), and one window has nothing"
        " unsaved at all ($MMDM_FILE_DIALOG_ANSWERS is not armed there: asking would be a named refusal, so 'it"
        " asked nothing' is read as 'this run is still green'). ONE more launch is the save branch that fails"
        " (the fed path sits in a directory that does not exist): that run is a NAMED refusal and the reading"
        " has to hold the window open. ONE more is the question that CANNOT BE ASKED (nothing unsaved -> no:"
        " unsaved changes plus an unarmed answer queue under the offscreen shell): that run is a NAMED refusal"
        " AND it has to finish at all (a modal exec() under a headless platform never returns, so 'this run"
        " ended' is the reading for 'not one modal was built offscreen'). The last FOUR are the counter-proofs,"
        " one launch each, because every injection ($MMDM_QUIT_PROMPT / $MMDM_QUIT_SAVE_ENTRANCE /"
        " $MMDM_SESSION_DIRTY) is read from the environment once when the process starts: drop the question,"
        " send the save branch round the script, fold the save point to always-clean, fold it to always-dirty."
        " Every other counter-proof of this module is the same judging functions fed doctored readings and"
        " starts no window at all. The reachability reading of the modal branch -- which read the guard and the"
        " one source of truth in the sources, with four counter-proof arms patching a copy and starting no"
        " window at all -- has moved to tests/test_141_the_sources_say_it.py"),
    "test_128_two_python_exports": (5, "the two Python exits are read off five mmdm_gui.exe launches: (1) the machine-readable exit (mmdm_gui --api-json), (2) the script entry (mmdm_gui python --script -- that one process imports both modules, asks one question with a closed set of answers, asks for one path and takes the three refusal arms; the answer queue is read once per process, so every arm has to run in that one process), (3) the same exit again in an EMPTY working directory (what it leaves on disk is only readable there) and, for the pure-read reading to have a control group, (4) the same exit again under a platform name Qt cannot initialise (it has to stay green and byte-identical) plus (5) the entry that really does build a window under that same name (it has to fail -- otherwise \"no window was built\" cannot be told from \"the platform happened to work\"). Five is the minimum: the exit starts no interpreter at all, so the module surface can never be read from it, and none of launches 1-3 can carry a different working directory or platform name. The command line side (its own --api-json, and the import probe that has to fail by name) is plain processes"),
    "test_91_console_and_executor": (31, "the console: one window per family reads a string of ops; the console output is fed one line at a time. 31 is what the worker's own counter reads for this module after ticket 08 (the counter is the judge: one launch more and this module's verdict is void). The launches that cannot share a window with anything else: the interpreter captures what the script prints (one window drives the whole string of ops: print, echo, crash, no-stdout, restore) and the script entry prints into its own text (the entry is a process of its own: two launches, one that prints and one that prints then crashes). Ticket 02's two injected runs are gone with the acceptance switch ticket 08 removed (each one fed one broken text, and that switch was read from the environment once per launch, so the two texts could never share a window either)"),
    "test_60_file_actions": (20, "the file-action family: ONE window per family drives that family's whole string"
        " of ops, and every criterion reads its own op's readings off it ([STEP] / [STATUS] carry the op index; the"
        " [DIALOG] rows are read by op index through the module's dialogs_of, which makes the caller name the ops"
        " that ask one, so a missing or an extra row is red). The families: the two import entries (one string -"
        " the two 'wrong kind of file' refusals run on the same two entries, and the four triggers that read the"
        " same answer queue), the four 'no session yet' refusals in one string, the two 'the project file is"
        " broken / the motion is missing' refusals in one string, the two 'save into a directory that does not"
        " exist' refusals in one string, the project-open string (three criteria read its op 0 / op 1), and the"
        " two contract criteria that read the very same trigger command line. 21 is what the worker's own counter"
        " reads for this module after that rewrite (it read 34 while every assertion started its own window, and"
        " the budget then was 31 - the number was not the criterion, the shape was). The launches that cannot"
        " share: the two runs that WRITE A NEW PRODUCT, one each (the built-in save script and the op that writes"
        " the other copy of the same product - a byte-for-byte comparison needs two new products), the"
        " save/load/save byte-identical run, the real-asset round trip (two: it saves once and then reads that"
        " file back and saves again), the timeline_dump that is compared against a window load, the answer queue"
        " that is EMPTY (a different injection), the three headless clicks with no injection at all, the one-off"
        " probes (--smoke-test and the parse-time refusal), and the single open-model run whose status bar is read"
        " while the process is still green (a family that carries a refusal cannot be that arm: its rc is not 0)"),
    "test_61_outliner_and_properties": (21, "outliner and properties: one window per family drives a string of ops and reads them op by op"),
    "test_62_viewport_timeline_binding": (25, "the viewport/timeline binding: one window per family drives a string of ops. 25 is what the worker's own counter reads: the two arms that reconcile a probe's pixels against the viewport bytes read that reading from the command line program's viewport_dump operator, which starts no window"),
    "test_63_export_baked_vmd": (22, "per-frame export of the bake: one window per frame (that is precisely what this family judges), the rest share"),
    "test_65_physics_in_the_window": (35, "physics in a real window: one window per family drives a string of ops and reads them op by op"),
    "test_66_viewport_navigation": (26, "viewport navigation: one window per family drives a string of ops"),
    "test_68_export_progress": (6, "export progress: one window per family drives a string of ops; the point-by-point progress sampling shares that one launch. 6 is what the worker's own counter reads for this module (ticket 08's full-tier reading: measured 6, the table said 7 - the number is the counter's, not a hand-copied constant; one launch more and this module's verdict is void)"),
    "test_69_strings_point_at_real_things": (1, "the things the box names: 1 is what the worker's own counter reads -- the walkthrough rows are the command line program's timeline reading (an operator there: no window), and what is left of this program is one window run"),
    "test_70_atomic_bake_products": (3, "atomic write of bake products: one window per family drives a string of ops. 3 is what the worker's own counter reads: the motion bytes the command line bake needs are materialized by that program's timeline reading (an operator there: no window)"),
    #   票 08 之后这一族的判据按概念切成五份（一份入口 + 四份模块），窗口冷启的账跟着**逐份**记：
    #   4 + 3 + 4 + 4 + 7 = 22，与拆之前那一行那一个 22 逐条对上（拆之前那一行写的是 22 = 16 + 5 + 1，
    #   并且记着票 02 从这里拿走过一次 mmdm_gui --help 的启动）。下面每一行的理由说的都是它自己那几次
    #   各买什么 —— 一处事实一处来源，谁都不从别处抄一个数。
    "test_92_control_port": (4, "the port's own contract, one window per family: the three reporting places (the stdout line / the file in the portable data directory / the status-bar cell) and the field set of an ordinary answer are read on one window; the three refusals that have to have done nothing share one; the misspelled-field refusal is one; the loopback-only binding is one. The client-shape arm (the fake server that only reads) starts no window at all, so it buys nothing here"),
    "test_92_kill_and_the_control_class": (4, "the control-class answers and the two kill families. One window each: the control-class arm (a window whose session really had readings first, so 'that answer carries none' is judged and not accidental); the kill that ends a run-away script while the window's thread is wedged; the kill that stops a cancellable long export **held open on the product's own hold seam** ($MMDM_EXPORT_HOLD: that export parks at its first frame progress boundary and the criterion releases it, so nothing here races a short bake); and the send-fault arm - that one pays its own launch because the window has to be started with $MMDM_CONTROL_PORT_SEND_FAULT=error,zero (a switch the wire thread reads before it starts), so that a send() that fails with a Win32 code and a send() that returns 0 bytes each happen exactly once there"),
    "test_92_limits_and_preferences": (7, "the three limits, the preference switch, the long task's status bits and the large response. The three-limits arm is one window (the three limits it reports, the timeout refusal that has to reach the client, the four levels of concurrent connections and the partial-send continuation all share it). The preference switch is four launches that cannot share, because each is a different answer about the same one line: a fresh install with no preference file, the preference file saying off, a value the file does not recognize, and the command line switch --no-port. The long-task status arm is one and the large-response arm is one"),
    "test_92_what_the_port_runs": (3, "what the port runs, one window per family. The operator arm (the same operator and the same parameters on the command line and through the port, compared word for word and byte for byte) is one; the script arm (the inline form and the file-path form on one window, so the two answers are compared against each other) is one; the port's invoke-edit arm (its own session with its own undo stack) is one. Those three are the whole module now, because the executor arm (it only reads the sources and starts no window) has moved to tests/test_141_the_executor_and_the_stepper_are_named_once.py"),
    "test_92_window_follows_the_port": (4, "the window and the port, one window per scenario. The window-follows-the-port arm is one window that runs the whole string of nine requests (load / set_frame / status / a misspelled field / kill / an invoke edit / a status / an undo) with a live widget reading before and after every one of them; the idle arm (two on-demand window readings on one window) is one; the modal arm (a dialog the window itself puts up while three requests are on the wire) is one; and the arm whose window thread is held is one: it parks an export on the product's own hold seam ($MMDM_EXPORT_HOLD, load ticket 08) so that 'that thread is busy right now' is constructed and the port is judged while it is, instead of racing a window of wall clock"),
    "test_98_mcp_can_act": (4, "the mcp verbs that can act: one offscreen window serves the operator / script / undo / refusal families, one real-display window proves the screenshot operator really writes that window as a PNG, and two headless script-entry runs print the two named refusal sentences the wrapper has to pass through (missing window and missing session - the non-Qt front end speaks a third one, because it holds no session at all, and that one is judged too, as a different sentence),"),
    "test_99_mcp_kill": (1, "the wrapper's kill verb: one window process for the whole module - the run-away script that wedges its thread, the kill that is answered anyway, and the status readings before and after all happen on that one window; the wire shape and the byte-for-byte pass-through (no window at all: the criterion builds its own stub port) has moved to tests/test_141_a_run_keeps_no_window.py, so that one window is the whole module"),
    "test_103_world_start_points": (3, "the world's two starting points: THREE launches, and they are the script entry's"
        " three edit arms (real-time / export / real-time-with-start-at-that-frame, which are each other's control group)."
        " Everything else this module judges is either a pair of timeline_dump arms -- which are an operator of the command"
        " line program since ticket 04 and start no window at all (the two --preview arms, the deterministic rerun, the"
        " default run, the refusal of a --preview name that is not one of the two, the project-file pair, and the two"
        " 'walked forward to that frame' controls) -- or a text criterion that starts no process. 13 was the count while"
        " those dumps were a window entry; 3 is what the worker's own counter reads now"),
    "test_102_command_phases": (1, "the per-phase readings of a command: one offscreen window runs the whole string of ops -- it opens the real"
        " fixtures, then runs one bracket each for a read command and an edit command, taking the on-demand phase reading before and after each -- and"
        " every criterion reads that one window's own numbers (the block by name, the set of top-level keys of an ordinary answer, and the"
        " accumulation only ever growing). One bracket is not one window: two launches here would only buy the same readings twice"),
    "test_105_evidence_leaves_the_ordinary_answer": (1, "the evidence leaves the ordinary answer: one offscreen window runs the whole string of"
        " requests -- it opens the real fixtures, reads the cells of an ordinary answer and of the answer to the named request (both from that"
        " session's own answers), takes one bracket over an ordinary edit and one over the named request (the on-demand phase reading before and"
        " after each), asks for an ordinary answer again after the naming, and finally loads the reproducible fixture so the named product can be"
        " compared with the bytes the command line writes for the same edit. One window is the point: the two key sets, the two phase brackets and"
        " the product all have to come from ONE session, and a second launch would only re-read the same numbers"),
    "test_106_the_appearance_leaves_the_ordinary_answer": (2, "the batch of bytes the viewport uploads leaves the ordinary answer, and the number it costs:"
        " one offscreen window runs the whole string of requests (it opens the real fixtures, reads the cells of an ordinary answer and of the answer to"
        " the named request, takes one phase bracket over an ordinary command and one over the named request, asks for an ordinary answer again after the"
        " naming, and reads the live widget readings through the on-demand op). What it costs is judged here as a **count** (the viewport_assembly call"
        " delta of an ordinary command against the named one); the per-call milliseconds used to be timed in a second, headless launch and have"
        " moved to bench -- that number cannot be read through the port at all (duration_ms carries a per-request floor and is a different"
        " account). The budget stays 2 as an **upper bound**: this module's suite half now buys one window, and nothing here starts a second"
        " process (tightening it to 1 needs this module's own cold-start reading, not a guess)"),
    "test_107_nothing_replays_unless_someone_names_it": (2, "in export preview nothing replays unless a request names it: one offscreen window runs the whole"
        " string of requests -- it opens the real fixtures, takes one phase bracket each for two commands that changed nothing, then pushes the world away"
        " (a scrub to a far frame and back, which the frame cache answers) and takes one bracket each for an ordinary command and for the named read that"
        " has to run the world back to the frame the session stands on -- and ONE window_probe launch runs the same shape on the window path (frame:5, then"
        " two selects) so the frame, the world's own sha256s and the bytes to upload can be compared op by op. Two launches is the minimum: the phase"
        " ledger is only readable through the port, and the world's frame and its readings are only printed by the probe. The command line bake that judges"
        " the delivery path is a plain process, not a window"),
    "test_111_one_world_machinery_two_policies": (4, "one world-advancement machinery with two policies: FOUR launches -- the "
        "4 script-entry arms (real-time / export / export-started-at-that-frame / the weakened counter-proof), one window "
        "each because each injection is read from the environment once per process. The eight timeline_dump arms of the "
        "same family (frame-rewound: export backwards / the direct scrub that is its control / real-time / the weakened "
        "counter-proof; world-inputs: the control without a seam / injected / injected-none / the weakened counter-proof) "
        "are an operator of the command line program since ticket 04: they read the same facts and start no window at all "
        "(12 before). The continue-on-the-same-frame criterion and both text criteria (physics_probe is a plain process, "
        "no window at all) have moved to tests/test_141_a_run_keeps_no_window.py and"
        " tests/test_141_the_sources_say_it.py"),
    "test_112_the_mode_is_a_session_cell": (5, "the preview mode is a cell of session state: ONE offscreen control port runs the whole string of requests (the default cell, the set-value switch, the refused unknown name, the undo stack over a switch, the project file and the three faces that read the same cell), ONE **real-display** control port proves a real window defaults to the real-time preview, ONE offscreen window_probe triggers the GUI menu action and prints the state line and the status bar, and TWO script-entry runs judge the entry parameter --preview (one that names the mode, one that names a bad one). Five launches is the minimum: each of them answers a question the other four cannot (the port surface, the real-window default, the menu and the status bar, the entry parameter's good arm, its refusal arm)"),
    "test_110_first_press_shows_the_session": (1, "the first press of the shutter after a port-driven cursor move: ONE **real-display** window"
        " runs the whole string of requests -- it opens the pendulum fixture, moves the cursor twice, and presses the shutter twice on each of those"
        " two frames, reading the on-demand widget reading before and after every press -- and every criterion reads that one window's own answers"
        " plus the PNGs it wrote. One window is the point: the reading is that all four presses (and the unhanded reading taken before them) happen"
        " on ONE session, and the second press of a frame can only be the same bytes as the first if nobody handed the window the session in between."
        " A second launch would only buy the same reading twice. It has to be a real display: offscreen is a shell with no pixels, so that command"
        " refuses by name there and there is no picture to compare (that half is judged elsewhere)"),
    "test_113_the_viewport_entries_take_the_preview": (3, "the viewport (gizmo) entries take the same preview"
        " parameter as the timeline family: THREE --help renders -- one per entry whose parameter table is compared"
        " word for word (the timeline family's reference entry and the two viewport entries left in that program),"
        " because that criterion reads what each entry really prints. 3 is what the worker's own counter reads. The"
        " two gizmo_dump runs of one and the same viewport script (one per preview name) and the refused --preview"
        " name are an operator of the command line program, which costs no window at all"),
    "test_116_edits_read_the_pose_before_physics": (2, "the viewport's mouse edits read the pose from BEFORE physics"
        " writes back: TWO launches, and they are the same panel edit through the script entry, one per preview name"
        " (that entry is a process of its own and each arm's own readings are the comparison's two sides). 2 is what"
        " the worker's own counter reads after ticket 05 moved the three geometry arms (two --profile stable, one per"
        " preview name, plus the no-world reference) and the two gesture arms to the operator face, which costs no"
        " window at all (7 before)"),
    "test_114_the_world_keeps_running": (2, "in the real-time preview the world keeps running on its own beats: ONE"
        " **real-display** control port carries the whole family of readings -- it is built hidden for the first seconds"
        " (the named injection $MMDM_WINDOW_HIDDEN_MS), so 'it stops while the window is not visible' and 'it carries on"
        " once it is visible again, without making up the time it was stopped' are read on the SAME window, together with"
        " the standing window that keeps the world running while the cursor does not move, the export preview that keeps"
        " it still, the scrub / edit / undo / redo that never reset the world, the session that is not there at all, and"
        " the resident beat's own phase name -- every one of them from that one window's own answers -- plus ONE offscreen"
        " window_probe that pushes frames with play:<n> and prints, op by op, that the frame moved and that each frame"
        " carried its own physics. Two launches is the minimum: the phase block is only answered by the control port and"
        " playback is only driven by the probe's play op, so the two halves of 'one beat, two mutually exclusive"
        " branches' cannot be read on one window (the exclusive shape itself is pinned as a text criterion, with a"
        " counter-proof)"),
    "test_117_the_real_time_criteria_and_their_anchors": (3, "the criteria of this family and their anchors: every"
        " criterion reads on-demand READINGS (the viewport identity, the hand-over count, the phase names, the world"
        " frame, the session state, and the two things a request can name -- appearance() and evidence()); not one of"
        " them reads pixels, so the fast tier never has to wait for a window's pixels (the pixel one is in the full"
        " tier, in the packaged acceptance, and pixels lag one event-loop round). Three launches is the minimum: ONE"
        " **real-display** control port (the real-time preview's own beats: the named appearance and the hand-over"
        " count move while the cursor, the viewport's frame and the world frame do not, the world frame stays ON the"
        " cursor's frame, and after switching to the export preview a cursor move leaves the two cells apart -- all of"
        " them from that one window's own on-demand readings) plus TWO script-entry arms of ONE and the same script"
        " (--preview real-time, then switching to export halfway / --preview export all the way): each arm's own"
        " evidence is that comparison's two sides, so no two of them can share a launch. Those three launches are"
        " the whole module now: the two text criteria and the three counter-proofs of the product path started no"
        " window at all and have moved to tests/test_141_the_sources_say_it.py"),
    "test_115_menu_face": (1, "the menu face of those same two commands: ONE window_probe clicks the menu item --"
        " it has to carry the same command name, really run it, and refuse by name outside the real-time preview --"
        " and that face is only readable through the probe"),
    "test_115_seed_transient": (2, "the seed transient: TWO launches -- the two arms of that family which name a"
        " frame: the real-time world seeded at the start frame, and the reset whose world lagged its cursor (it reads"
        " the bytes of the frame the reset seeded). Both are script entries; the two timeline dumps that used to be"
        " read here are an operator of the command line program since ticket 04 and start no window at all (4 before)"),
    "test_115_start_frame_hint": (3, "the start-frame hint: THREE script entries, each a different opening"
        " declaration and therefore a different session -- all-export (the reference), real-time + --start N (the"
        " arm whose answer has to carry the named hint, and the twin of a world seeded on that frame), export +"
        " --start N (the arm that must not)"),
    "test_115_switching_and_resetting": (2, "switching and resetting the physics: TWO launches -- ONE offscreen"
        " control port carries the whole family on the SAME session (the switch to the export preview with its"
        " synchronous rebuild and the continuous run from the start frame, the switch back that keeps the world,"
        " switching back and forth, the reset in place and the named refusal outside the real-time preview), plus"
        " the port whose world lags its cursor when the reset lands (that one reads the bytes of the frame it seeded)"),
    "test_119_nothing_replays_unless_named_in_real_time": (2, "in the real-time preview no command pays the"
        " replay-to-your-frame account any more, and the export path still pays it honestly: TWO offscreen control"
        " ports, one per preview, and each of them runs the whole small script (three frames far apart, a real edit"
        " at each, and the named read that follows it) ONE REQUEST PER COMMAND, reading the on-demand phase block"
        " before and after every command -- the two arms are one and the same script one word apart (the declared"
        " copy), so no two of them can share a launch. TWO launches is the minimum: one window cannot be in both"
        " previews at once, and every reading this criterion compares is that run's own numbers (the per-command"
        " phase deltas, and the product the script names at the end of each arm). The minute-long 268-command arms"
        " are ticket 09's ticket readings, not a fast-tier case"),
    "test_121_the_digest_operator": (2, "the digest operator (the one place that computes a content digest on"
        " request): one offscreen window runs the whole string of requests -- the three scopes against the values"
        " today's producers hand over (read from that same session), the two phase brackets (a command that"
        " changed nothing, and the digest request), the two pin refusals, the unknown scope, and the before / after"
        " of one real edit -- the 64 digits of that frame's digest are read from one timeline_dump run, which"
        " is an operator of the command line program since ticket 04 (the port has no reading for it, and that"
        " operator starts no window at all: 3 before), and one"
        " window_probe launch runs the third face (the console entry, i.e. the very same operator execution, on its"
        " own session). Two launches is the minimum: the port's fixtures and the console's own session cannot be the"
        " same process (the frame digest no longer needs a launch of its own), and every criterion reads those runs'"
        " own numbers"),
    "test_122_the_beat_clock_keeps_its_schedule": (1, "the beat clock after the window thread was held: ONE"
        " **real-display** control port carries **both** tiers (3 s and 6 s) -- the thing that holds the window"
        " thread is a script run on that window's own thread (a run_script with a time.sleep in it, the same"
        " thing as one long export command), and every cell this criterion reads is that one window's: the phase"
        " account (op=phases), the clock's own two numbers (op=widgets), the holding script's own report of how"
        " long it held the thread, and the 12 s of sampling after each release. One launch is the minimum: 'this"
        " clock, held, comes back without making up the lost time' is one clock's own history, so the two tiers"
        " have to be the same process -- a second launch would be a different clock (a fresh anchor and a fresh"
        " beat count) and the reading would be about that one instead"),
}

#: 判据的**宿主分布**（票 08 的迁移清单；**唯一一份**）。这两张表合起来 = 上面那张预算表的键集，
#: 中间没有第三种去处：
#:
#:   * WINDOWLESS_HOST_MODULES：判的事**只碰会话**的那些模块 —— 它们开在一台**没有窗口**的宿主上
#:     （`mmdm --session start` 起的 mmdm.exe，一个 Qt 进程都不起），所以预算表里没有它们。理由说的是
#:     "这一族判据要的那条缝为什么在**另一台**宿主上照样成立"（口径一个字不改）。票 08 搬的是
#:     "形状不变就能搬"的那一小撮；**票 14 把"跑了脚本才看得见"的那一族整个搬完了**（那一族从前一条条
#:     都留在 [script-blocked] 那一类里）。
#:   * WINDOW_HOST_REASONS：留在带窗口的宿主上的那些 —— 每条理由都**点名它属于哪一类**（以 [类别]
#:     开头，那几类各自的定义见下面的 WINDOW_HOST_CLASSES）。票 14 搬完之后**没有一行是被脚本那条理由
#:     留下的**：搬走的那几行带着它们的理由进了上面那张表，而留下的那两行是被**别的原因**留下的
#:     （判窗口那一跑的 / 读数来自界面层里的**进程入口**的），理由逐条非空、各自点名自己那一类。
#:
#: 这两张表怎么来的、以及那一族为什么搬得动，见票 11 的 Decision（用户拍 (A)：把脚本那条缝还给宿主）
#: 与票 13 的收账（那条请求在那台上真的跑、拒绝落在**那一条能力**上）—— 这里不重复它们的证据。
WINDOWLESS_HOST_MODULES = {
    "test_97_mcp_skeleton": "the mcp wrapper is a **client of the port**: the only host launch in this module is one live port it talks to through the wrapper, and the two requests it puts on that wire are op=status and one named operator (a refusal arm). A host with no window serves both (its table is status / run_operator / run_script / phases / kill / quit), the readings it takes are that answer's own cells (the same bytes on both hosts), and a host that is not a Qt process means this module starts no window at all - so the criterion reads exactly what it read before, one host over",
    "test_109_the_cost_stops_growing_with_the_project_size": "the behaviour half of this family is a"
        " string of **run_script** requests on ONE session (the real model opened, then for each of the three"
        " motion scales -- 1x / 2x / 4x, built by tools/mmd_harness/scale_motion.py into that module's own"
        " temp root -- the scale's motion loaded, three brackets over the same read-only script and two over"
        " the same edit, each bracket reading the on-demand phase block before and after), and every"
        " criterion reads that run's own numbers: the phase account's call counts (op=phases) and the undo"
        " depth out of the answer's own state block. A host with no interface layer really runs that script"
        " on its own session (the launch is one mmdm.exe, which does not link Qt) and serves the requests"
        " this module sends (run_script / phases), and the readings it takes are counts, not the window's"
        " own cells -- so the criterion reads exactly what it read before, one host over. One host is still"
        " the point: the three scales have to be measured on ONE session (a fresh launch per scale would pay"
        " a different warm-up inside the first bracket of each scale, and the paired readings would not be"
        " comparable), and that one launch starts no window at all",
    "test_125_the_readings_are_their_own_operators": "the four named readings are asked through the"
        " **operator face** on ONE session (run_operator, context=invoke) and the same readings are asked"
        " through the **script face** (the JSON the script prints), each bracket reading the on-demand phase"
        " account before and after; every cell this criterion compares is that same session's own answer, and"
        " every counter-proof is arithmetic over those readings. A host with no interface layer serves exactly"
        " those two faces (run_operator / run_script / phases) and really runs the script on its own session"
        " (the launch is one mmdm.exe, which does not link Qt), so the readings are the same bytes one host"
        " over; one session is still the point - the two faces have to answer the same document (a second"
        " launch would be another session's document, not the one this comparison is about), and that one"
        " launch starts no window at all",
    "test_104_edit_digest_once": "the whole family is one string of **run_script** requests on ONE session"
        " (the real fixtures opened, one cheap frame warmed, then one bracket each for a command that changed"
        " nothing, one that really changed the edit data, and one that writes the same value again), and"
        " every criterion reads that run's own numbers: the port's phase account (op=phases, read before and"
        " after each bracket) and the undo depth out of the answer's own state block. A host with no"
        " interface layer really runs that script on its own session (a host launch is one mmdm.exe, which"
        " does not link Qt) and serves the requests this module sends (run_script / phases), so the readings"
        " are the same bytes one host over; one bracket is not one host - the brackets have to run on ONE"
        " session to mean anything (a fresh launch would reload the fixtures and start from an empty memory),"
        " and that is one launch of a host that starts no window at all",
    "test_101_the_queued_request_gets_its_answer": "the wrapper is judged as an **external tool** on ONE host:"
        " the one long request that really runs 220 s (a self-timed spin script carrying a marker file that"
        " proves it is running) and the one ordinary request that queues behind it are two wrapper calls against"
        " that one host, and the reading is the **port's own** queue account (queue.waited_ms > 120000, with the"
        " 120.0 s at which the environment tears down a half-closed idle connection falling inside it -"
        " ADR-0034). A host with no interface layer serves both calls (run_script, and the queue account every"
        " answer's envelope carries) and really runs that script on its own session, so the reading is the same"
        " bytes one host over; one host is still the point - \"a request that queued for two minutes still gets"
        " its answer\" is one queue's own history (a second launch would be another queue), and that one launch"
        " starts no window at all",
    "test_108_the_packaged_texts_say_what_an_ordinary_answer_carries": "the document's own example is fed"
        " **verbatim** to the wrapper's py verb on ONE session (run_script), and the criterion compares what it"
        " printed with the cells that same session really answers with when they are named - so the two readings"
        " have to come from **that one session**. A host with no interface layer really runs that script on its"
        " own session (the launch is one mmdm.exe, which does not link Qt) and serves run_script, so both sides"
        " of the comparison are the same bytes one host over; one session is still the point (a second launch"
        " would be another session's cells), and that one launch starts no window at all. The three texts"
        " themselves are rendered from --api-json, which is a plain process either way",
    "test_118_the_packaged_texts_say_which_copy": "the preview script the document itself shows is fed"
        " **verbatim** to the wrapper's py verb on ONE session (run_script), and the cell it printed is compared"
        " with what **that same session** answers through the port (read before and after that run) and with the"
        " two names --api-json declares for the switch - so both readings have to come from that one session."
        " A host with no interface layer really runs that script on its own session (the launch is one mmdm.exe,"
        " which does not link Qt) and serves run_script, so the comparison is the same bytes one host over; one"
        " session is still the point (a second launch would be another session's cell), and that one launch"
        " starts no window at all. The three texts themselves are rendered from --api-json, which is a plain"
        " process either way",
}

#: 类别的**定义**（唯一一份）：每一条留下的理由都以 [类别] 开头，由 host_distribution_problems() 钉住。
#: 这四个类别是**留下的那批自己说的原因**（票 14 的票面点了不动：判窗口那一跑 / 判被测形状本身 /
#: 读数来自界面层里的**进程入口** / 包里的产物）。
#:
#: **[script-blocked] 那一类没有了** —— 它随票 14 一起删掉：票 14 把那一类里**每一行**都搬到了没有窗口
#: 的宿主上（搬走的是启动器，期望值一个字节没动），于是"驱动的是 run_script"不再是任何一行留在窗口
#: 宿主上的原因。没有行的类是对世界的一句假话，所以那个键整条删掉，不留在表里当装饰。
WINDOW_HOST_CLASSES = {
    "judged-shape": "what it judges is a shape itself (the set of top-level keys of an ordinary answer, or the bracket around one command that is one request): ticket 14 own ticket text keeps these out",
    "window-run": "what it judges is a window, a live widget, pixels, a screenshot, a menu, geometry or RHI - or the object under test is the window program itself: ticket 14 own ticket text keeps these out",
    "interface-entry": "its readings come from a **process entry point** that lives in the interface layer only (timeline_dump / gizmo_dump / gizmo_probe / timeline_probe / viewport_dump / viewport_render / rhi_probe / window_probe / python --script / --smoke-test): none of those is an op the host with no window serves, and ticket 13 gives that host the port run_script op - not a process entry",
    "packaged-artifact": "the evidence is the packaged artifact (the release action), not a running session",
}

WINDOW_HOST_REASONS = {
    "test_13_gui_shell": "[window-run] the object under test is the window program itself: its --smoke-test report (platform name + the key widgets and their sizes), its version and screenshot entry points and its python script entry - none of those exists in a program that has no Qt",
    "test_14_viewport": "[window-run] what still starts a window here is the **pixel and RHI** half: viewport_render really draws a frame and writes a PNG, rhi_probe asks this machine's backend, --screenshot writes the window, --smoke-test builds the widget tree, and the entries' own --help renders are that program's. It no longer holds the data-path half: the viewport dump's geometry / vertices / matrix digests are read from the command line program since ticket 06 (the assembly is a library function; no widget has to be attached)",
    "test_15_timeline": "[interface-entry] what still starts a window here is the timeline_probe / timeline_window pair: the probe's live panel rows and the real-window run are interface-layer process entry points (no host that serves requests has a panel to read or a picture to write). The timeline_dump half of this module is an operator of the command line program since ticket 04: it answers the same request there, so it no longer holds this row",
    "test_16_selection": "[window-run] what still starts a window here is the live-widget half of the two mouse entries: gizmo_probe really drives the viewport's own controls and compares them with a headless twin, gizmo_window really draws, those two entries' own --help renders and the duplicate-parameter family loop are those entries' declaration face, and the smoke arm reads the window's key widgets. Those readings exist only where the widget is attached (the object under test is a live widget and, in the smoke arm, the window program itself). The gizmo reading (gizmo_dump: the pick family, the op grammar, the refusals) is an operator of the command line program and starts no window at all",
    "test_18_keyframing_loop": "[window-run] what still starts a window here really draws: the gizmo_window arms write PNGs of that window and re-upload after every edit, two arms are refusals of that real-window entry, and one is the smoke arm - pixels and a live viewport exist nowhere else. The viewport bytes those arms are reconciled against are assembled by the command line program's viewport_dump operator, and the gizmo reading is an operator there too: neither starts a window",
    "test_28_gui_screenshot": "[window-run] the readings are pixels and the window itself: the three screenshot products (size / font catalogue / written PNG), the geometry-and-pixels run and the headless refusal - a host with no window has no picture to write",
    "test_33_write_back": "[interface-entry] the ONE window left here is the probe entry's own contract: gizmo_probe refuses a data-path operator by name and names gizmo_dump, which is a reading of that interface-layer entry point and of nothing else. The eighteen gizmo_dump runs of the same family are an operator of the command line program since ticket 05 and start no window at all",
    "test_34_session_camera": "[window-run] what still starts a window here is the smoke arm: it reads the window's key widgets and its camera menu rows, and a live widget is what the reading is about. The timeline_dump, viewport_dump and gizmo_dump halves of the same family are operators of the command line program since tickets 04, 06 and 05",
    "test_36_session_honesty": "[interface-entry] the self-report is read off the timeline_probe entry point with real fixtures: that entry is an interface-layer one. The timeline_dump and gizmo_dump halves of the same family are operators of the command line program since tickets 04 and 05",
    "test_59_window_wiring": "[window-run] the object under test **is** the wiring between a session and its widgets: every reading is a live widget row or the probe's op-by-op lines, and the refusal arm needs a window with no session",
    "test_64_window_input_parity": "[window-run] input parity: the readings are what a live window does with mouse and keyboard input, per family",
    "test_67_help_is_visible": "[window-run] the readings are the window program's help text and its menu rows (what a user can see and reach in that program)",
    "test_77_world_advance": "[interface-entry] the two arms are two window_probe runs (one per profile), and window_probe is an interface-layer entry point",
    "test_82_i18n_catalog": "[window-run] the text catalog is read as the **window program** renders it: one window per language plus the menu rows and a window_probe run",
    "test_87_gui_entries": "[window-run] the object under test is the window program's own entry face: the parameter"
        " table each of those 12 entries renders, the visibility partition, whether the internal entries stay"
        " callable, whether an entry refuses a name it does not declare, and the names its help starts a line with"
        " against that program's declaration table -- every reading is a run of that program (one render per entry,"
        " one probe per entry, two refusal probes per entry). tests/test_90_help_matches_the_binary, which ticket 07"
        " merged in, judged the same subject from the other side: the help that program prints and the parameter"
        " parser it really runs. Both halves are about that exe and about no host that has no window: there is no"
        " request on that host that answers either of them",
    "test_88_viewport_entries": "[interface-entry] what still starts a window here is the pixel and RHI half (viewport_render's PNG, rhi_probe's backend) together with those two entries' own --help renders: what that program prints about its own declarations, and which parameters it refuses by name. The data-path reading (viewport_dump) is an operator of the command line program: its parameter table, its named refusals and the bytes it writes are read there, and the refusal-sentence arms read that operator's own sentence",
    "test_89_session_source_group": "[interface-entry] the session's source parameter group is exercised through the window's entries and probes (byte-identical command lines share one window): the entries are interface-layer ones",
    "test_91_console_and_executor": "[window-run] the console front end lives in the window (its text is what that window captured), and the ConsoleDrivesTheSessionInFrontOfTheUserTest family is read through window_probe rows: what is left here is that live front end",
    "test_92_control_port": "[window-run] the readings are the live window's own: the port number is read out of the status-bar cell, and an ordinary answer's field set is judged on the two on-demand blocks (widgets / window) - a host with no window has neither the cell nor those blocks",
    "test_92_kill_and_the_control_class": "[window-run] the window is what several arms turn on: the window block's own counter of answers that could not be written (the send-fault window) and the kill that ends a run-away script while the window's thread is wedged; and one arm has to be started with the send-fault switch, which no other host launch carries",
    "test_92_limits_and_preferences": "[window-run] the preference switch is judged on the window program's own command line and its own report line (a fresh install / the file saying off / a value it does not recognize / --no-port), and the large-response arm reads the window block's poll counter - a host with no window prints none of that",
    "test_92_what_the_port_runs": "[window-run] the session readings the invoke-edit arms judge come from the on-demand widgets block (a live widget reading), and the same arm drives the port's invoke path: a host with no window has no widgets block to read",
    "test_92_window_follows_the_port": "[window-run] the whole family is the window following the port: live viewport / timeline-panel readings before and after every request, the on-demand window block, and a modal dialog that the window itself puts up",
    "test_98_mcp_can_act": "[window-run] the wrapper's acting verbs put run_script on the wire (op=py is the surviving verb): **ticket 12/13 take that blocker away**. What keeps this module on the window host is its **real-display** arm - it proves the screenshot really writes that window as a PNG and that the pixels follow a change made through the wrapper, and a host with no window has no picture to write",
    "test_99_mcp_kill": "[window-run] two of the things it judges are the **window's own**, and neither exists on a host with no window: tests/test_99_mcp_kill.py:113 sends op=window (WINDOW_REQUEST) and :633 window_reading() reads that answer, because the event_polls / statusbar_port cells only come back in the on-demand window block (:634); and the class ties the kill to that one live counter - tests/test_99_mcp_kill.py:742-747 asserts after_polls > before_polls, i.e. the window's own poll counter really moved across the wedging. The point of the whole family is the other one: tests/test_99_mcp_kill.py:771 test_the_kill_was_answered_while_the_window_thread_was_stuck() - the command still gets through and answers within 5 s **while** that window's thread really is wedged in an endless loop (:777-779). A host with no window has neither that block nor that thread",
    "test_102_command_phases": "[judged-shape] a command here **is** one script request (a read command is several ops in one request), so the request boundary the phase account is read over is the script's own; and the same session also reads the **widgets** block, which a host with no window does not have at all. Two reasons, and ticket 14's own text keeps this kind out",
    "test_103_world_start_points": "[interface-entry] what still starts a window here is the script entry's three edit arms (real-time / export / real-time-with-start-at-that-frame): the python script entry is an interface-layer process entry point. The timeline_dump pairs that are the rest of this module are an operator of the command line program since ticket 04, so the same request answers there",
    "test_105_evidence_leaves_the_ordinary_answer": "[judged-shape] what is judged includes **the set of top-level keys of an ordinary answer**: that set is the answer's own shape, and ticket 14's own text keeps this kind out (it is not a host question)",
    "test_106_the_appearance_leaves_the_ordinary_answer": "[window-run] run_script drives the string (ticket 12/13 take that away), but the **widgets** block is read on that same session and one more launch runs the python entry headless for an in-process timing the port cannot carry: a host with no window has neither",
    "test_107_nothing_replays_unless_someone_names_it": "[window-run] the phase brackets are taken around run_script commands (ticket 12/13 take that away) **and one arm is a window_probe launch** on the window path (frame:5 and two selects compared op by op): window_probe is a process entry point of the interface layer, which ticket 13 does not give that host",
    "test_110_first_press_shows_the_session": "[window-run] the reading is four shutter presses on ONE session plus the PNGs they wrote: it has to be a real display (an offscreen shell refuses by name and there is no picture to compare)",
    "test_111_one_world_machinery_two_policies": "[interface-entry] four of its arms are script-entry runs of the same string of session actions: the python script entry is an interface-layer process entry point, and each arm's injection is read once per process, so no two of them can share a launch. The eight timeline_dump arms of the same family are an operator of the command line program since ticket 04 and start no window at all",
    "test_112_the_mode_is_a_session_cell": "[window-run] five launches: a real-display port (a real window defaults to the real-time preview), a window_probe that clicks the menu action and reads the status bar, two script-entry runs for the entry parameter, and one offscreen port",
    "test_113_the_viewport_entries_take_the_preview": "[interface-entry] what still starts a window here is the three --help renders of the entries (the timeline family's reference entry and the two viewport entries left in that program): that criterion reads what each **entry** really prints. The two gizmo_dump runs of the same viewport script and the refused --preview name are an operator of the command line program",
    "test_114_the_world_keeps_running": "[window-run] a **real-display** control port carries the family (the hidden-window injection and the resident beat) and one the probe's own play op drives frames: the widgets block and a real display are exactly what a host with no window does not have",
    "test_115_menu_face": "[window-run] the reading is a window_probe click on the menu item (that face is only readable through the probe)",
    "test_115_seed_transient": "[interface-entry] the two arms are runs of the python script entry (the real-time world seeded at the start frame, and the reset whose world lagged its cursor): that entry is an interface-layer process entry point. The two timeline dumps of the same family are an operator of the command line program since ticket 04 and start no window at all",
    "test_115_start_frame_hint": "[interface-entry] the three arms are **script entries** with three different opening declarations (all-export / real-time + --start N / export + --start N): the python script entry is a process entry point of the interface layer, and ticket 13 gives that host the port's run_script op - not that entry",
    "test_115_switching_and_resetting": "[interface-entry] its readings come from a **process entry point** of the interface layer: the family itself is driven through the port's run_script (which ticket 13 does serve on the host with no window), but every comparison is made against the arm at tests/switch_reset_support.py:302 the_from_the_start_arm(), which goes entry_arm() -> run_script_entry() and starts **mmdm_gui.exe python --script** (tests/switch_reset_support.py:328-336 runs that process, its argv is built at :347) - and that arm's two printed cells and its bone-dump sha256 are the reference in tests/test_115_switching_and_resetting.py:551 and :570. Ticket 13 gives the windowless host the port's run_script **op**, not that process entry, so the arm stays here",
    "test_116_edits_read_the_pose_before_physics": "[interface-entry] what still starts a window here is the panel arm: the same panel edit through the script entry, one per preview name (that entry is a process of its own). The three pose arms and the two gesture arms are gizmo_dump runs, which are an operator of the command line program since ticket 05 and start no window at all",
    "test_117_the_real_time_criteria_and_their_anchors": "[window-run] a real-display control port carries the real-time beats and two arms are script-entry runs of one and the same script: the on-demand readings include the widgets block",
    "test_119_nothing_replays_unless_named_in_real_time": "[judged-shape] every command of the small script is one request and the phase bracket is taken around exactly that request - the criterion is about **that** boundary (its own text says ONE REQUEST PER COMMAND), and ticket 14's own text keeps this kind out",
    "test_121_the_digest_operator": "[interface-entry] two launches: one offscreen port whose strings are run_script requests (ticket 12/13 take that away), and one window_probe that runs the console face on its own session - the probe is an interface-layer process entry point, which ticket 13 does not give that host. The timeline_dump whose report carries the frame digest the port does not have is an operator of the command line program since ticket 04, so that reading no longer holds this row",
    "test_122_the_beat_clock_keeps_its_schedule": "[window-run] the whole reading is one **real-display** control port whose window thread is held by a run_script (two tiers on one and the same clock), and the widgets block carries the clock's own two numbers",
    "test_124_session_actions_are_operators": "[interface-entry] two launches: a **script entry** (mmdm_gui python --script: the mmdm module builds the interaction context out of that session binding) and one offscreen port that refuses the two window actions by name. Ticket 13 gives the windowless host the port's run_script op, **not** a process entry, so the entry arm stays",
    "test_126_the_account_and_the_front_end_record": "[window-run] two launches: one window probe drives the string and reads the live status-bar cell, and one offscreen port answers run_script (the account's slice in the run answer): both the probe and the script op are interface-layer ones",
    "test_127_the_answer_says_it_refused": "[interface-entry] four launches: one offscreen port runs the whole string as scripts (ticket 12/13 take that away), two arms are processes started with $MMDM_OPERATOR_ANSWER_REFUSAL (read once per process), and the fourth is a **script entry** whose refusal escapes as the process code: that entry is a process entry point, which ticket 13 does not give that host",
    "test_128_two_python_exports": "[window-run] five mmdm_gui.exe launches (the machine-readable exit, the script entry in a working directory, the same exit again under a platform name Qt cannot initialise, and one that really does build a window): the object under test is the window program's python export",
    "test_129_one_name_two_paths": "[interface-entry] four launches: two **script entries** (one runs both faces in one session, one carries the pin's counter-proof switch), a **window_probe** that drives the console front end's invoke, and one offscreen port. The entries and the probe are interface-layer process entry points, which ticket 13 does not give that host",
    "test_130_quit_with_save_prompt": "[window-run] the quit prompt is a modal inside a real window and the menu row is what triggers the built-in script: each of the nine launches reads one step of that one session's own history",
    "test_131_the_old_face_is_deleted": "[interface-entry] three launches: a **script entry** runs the probe (the declaration table's refusals), a **window_probe** feeds the same probe to the console front end, and one offscreen port runs it as a run_script (ticket 12/13 take that one away; the two process entries stay)",
    "test_132_typed_operator_parameters": "[interface-entry] two launches: one offscreen port answers the ill-shaped value on both execution paths (it uses run_script too, which ticket 12/13 take away) and one **script entry** whose refusal escapes as the process code: that entry is a process of its own, which ticket 13 does not give that host",
    "test_134_the_port_declares_what_this_host_serves": "[window-run] two launches: the window program's machine-readable exit (the interface layer's half of the two tables is only readable there) and one offscreen window with its control port that answers the three on-demand requests - the half that is missing is read from a host that **has** that layer",
    "test_135_the_windowless_host_edits": "[window-run] one launch is an offscreen window with its control port: it is the reading that the very same refusal is worded word for word on the host that does have a window layer (through the port path and through the python export path inside that one process)",
    "test_138_run_script_really_runs_on_a_windowless_host": "[window-run] one launch is an offscreen window with its control port: it is the **second** host of 'the same script gives the same conclusion on both hosts' -- the host that has the interface layer. The other host, where this module's own readings come from (the script running, that one capability refusing by name, the kill), is a background host (mmdm.exe), which is not a window process at all. Nothing can be shared between the two: the comparison is between two processes, and the block of window readings is not read here at all",
    "test_60_file_actions": "[window-run] the file-action family runs through the window's own menu rows and dialogs (the [DIALOG] rows are read by op index): menus and dialogs are widgets of a live window",
    "test_61_outliner_and_properties": "[window-run] the outliner and the properties panel are widgets: every reading is a live row of those panels plus a screenshot",
    "test_62_viewport_timeline_binding": "[window-run] the binding between the viewport and the timeline is a widget-level fact (cursor moves, timeline row, viewport repaint) plus a screenshot",
    "test_63_export_baked_vmd": "[window-run] the export is driven and read through the window's menu rows and probes, one window per frame of the bake: the per-frame-ness is what that family judges",
    "test_65_physics_in_the_window": "[window-run] physics in the window is read off the window's own rows and probes (every reading is what that live window shows after a string of ops)",
    "test_66_viewport_navigation": "[window-run] viewport navigation is mouse and keyboard input into a live viewport plus its screenshot",
    "test_68_export_progress": "[window-run] the progress the export reports is the window's own progress row sampled point by point while a live window really exports",
    "test_69_strings_point_at_real_things": "[packaged-artifact] the readings are the strings a real window names and the package's contents: the box is the window program and its menus",
    "test_70_atomic_bake_products": "[window-run] the bake is driven through the window's entries and its status rows, plus the mid-way failure path of a real window run",
}

#: 「窗口冷启」= 一次窗口二进制的进程启动。数它的钩子按**可执行文件名**认（不依赖 PATH /
#: 环境变量），所以这条判据在任何机器上数的是同一件事。
WINDOW_BINARY_NAME = "mmdm_gui.exe"

#: 报告里最多带多少条窗口命令行样本（超预算时点名用；再多只是噪声，命令本身可以重跑复现）。
COLD_START_COMMAND_SAMPLE = 12

#: 模块源码里那一句「本模块起窗口」的声明（注释形式）。它让「哪些模块该在预算表里」这件事
#: 由**模块自己**写出来，而不是由 runner 猜 —— 猜的那一版会把「import 了 launcher」与「真的起窗口」
#: 混为一谈，而预算要管的是后者。
WINDOW_MODULE_MARK = "WINDOW-MODULE:"


#: 模块源码里那一句「本模块判的是测试/构建入口机器本身」的标记（注释形式，与上面两句同族）。
#: 形状：`# SELF-TEST-MODULE: <被测入口> -- <它判哪一面>`，被测入口是 tests/run_all.py /
#: mise run test / mise run build 三者之一。它与 SELF_TEST_ONLY 那张表**双向**判
#: （漏登记 / 多登记 / 被测入口为空都红并点名，见 self_test_registry_problems()）。
SELF_TEST_MODULE_MARK = "SELF-TEST-MODULE:"


def cpu_count():
    return os.cpu_count() or 1


def default_jobs():
    return max(1, min(cpu_count(), DEFAULT_JOBS_CAP))


def host_distribution_problems(windowless, reasons, budgets):
    """判据的**宿主分布**那两张表（票 08 的迁移清单）：模块真实存在、理由非空、且与预算表**双向**。

    这是那份迁移清单的机器判法 —— 光写在注释里的清单迟早会漂，而"哪些判据开在哪台宿主上"是这一票
    的结论：

    * WINDOWLESS_HOST_MODULES（**改走**没有窗口的宿主的那些）里的模块必须**不在**预算表里：它们一条
      窗口冷启都不占，而预算表是"哪些模块起窗口"那份声明（两处都写上 = 一句话两个去向）；
    * WINDOW_HOST_REASONS（**留下**的那些）必须与预算表**逐键对上**：漏登记的那个模块会从迁移清单里
      悄悄消失，多登记的那个写着"我留在窗口宿主上"却没有冷启预算。

    理由为空与预算表那一条同一个口径（每一条都要说清为什么），措辞不判。
    """
    problems = []
    for name in sorted(windowless):
        if not os.path.isfile(os.path.join(HERE, name + ".py")):
            problems.append("%s: tests/%s.py does not exist (every module in the host-distribution table has to really exist)"
                            % (name, name))
        if not str(windowless[name] or "").strip():
            problems.append("%s: the reason is empty (a module that moved to the host with no window has to say why its criteria read the same there)"
                            % name)
        if name in budgets:
            problems.append("%s: it is registered as running on the host with no window **and** as having a window cold-start budget (one module, one host)"
                            % name)
    for name in sorted(reasons):
        if not os.path.isfile(os.path.join(HERE, name + ".py")):
            problems.append("%s: tests/%s.py does not exist (every module in the host-distribution table has to really exist)"
                            % (name, name))
        reason = str(reasons[name] or "").strip()
        if not reason:
            problems.append("%s: the reason is empty (a module that stays on the host with a window has to name what it needs there and the host with no window does not serve)"
                            % name)
            continue
        tag = reason[1:].split("]", 1)[0] if reason.startswith("[") and "]" in reason else None
        if tag not in WINDOW_HOST_CLASSES:
            problems.append("%s: its reason does not start with one of the known host classes %s (got %r): the migration list has to say which kind of blocker it is"
                            % (name, sorted(WINDOW_HOST_CLASSES), reason[:60]))
        elif not reason.split("]", 1)[1].strip():
            problems.append("%s: its reason is only the class tag [%s] (every entry has to say what that module needs)"
                            % (name, tag))
    for name in sorted(budgets):
        if name not in reasons:
            problems.append("%s: it has a window cold-start budget but the host-distribution table does not say why it stays there"
                            % name)
    for name in sorted(reasons):
        if name not in budgets:
            problems.append("%s: the host-distribution table says it stays on the host with a window, but it has no window cold-start budget"
                            % name)
    return problems


def registry_problems(table):
    """名单里每条都要真的对得上一个模块，且理由非空。"""
    problems = []
    for name in sorted(table):
        if not os.path.isfile(os.path.join(HERE, name + ".py")):
            problems.append("%s: tests/%s.py does not exist (every module in the registry has to really exist)" % (name, name))
        if not str(table[name] or "").strip():
            problems.append("%s: the reason is empty (every exclusion has to say why it is excluded)" % name)
    return problems


def declared_window_modules():
    """哪些模块声明自己起窗口 —— 读的是各模块源码里那一句**结构化**声明，不猜它 import 了什么。

    这份名单是预算表的**反向那一半**：某个模块开始起窗口却没登记预算 ⇒ 它不受任何约束 ⇒
    「冷启次数是被判出来的」这句话对它是假的。
    """
    found = []
    for name in module_names("test_*.py"):
        try:
            with open(os.path.join(HERE, name + ".py"), "r", encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            continue
        if WINDOW_MODULE_MARK in text:
            found.append(name)
    return found


def self_test_marker_comment_line(text):
    """那一句 SELF-TEST-MODULE: marker 在不在**注释**里 —— 与 marker_comment_line 同族。

    先按子串预筛再 tokenize：正文里出现 "SELF-TEST-MODULE:" 这个**字符串**（判据自己就有一份，
    夹具与文档里也有）不算 marker。marker 的形状就是一句注释，所以只有 COMMENT token 算数 ——
    用 grep 的话，一份**谈论**这套声明的模块会被当成自检模块，判据把自己判红了。
    """
    import io as _io
    import tokenize
    if SELF_TEST_MODULE_MARK not in text:
        return None
    try:
        tokens = list(tokenize.generate_tokens(_io.StringIO(text).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return None
    for token in tokens:
        if token.type == tokenize.COMMENT and SELF_TEST_MODULE_MARK in token.string:
            return token.string.strip()
    return None


def self_test_marker_entry(text):
    """那一句 marker 里的**被测入口**（`--` 前面那一段）；没有 marker => None。"""
    comment = self_test_marker_comment_line(text)
    if comment is None:
        return None
    body = comment.split(SELF_TEST_MODULE_MARK, 1)[1].strip()
    return body.split("--", 1)[0].strip()


def declared_self_test_modules():
    """哪些模块源码里写了 SELF-TEST-MODULE: 那一句标记（读的是**注释** token，不猜）。

    这份名单是 SELF_TEST_ONLY 那张表的**反向那一半**：某个模块写了标记却没登记 ⇒ 它会静默
    落进快档（判测试机器的那批从此读不出覆盖了什么）。
    """
    found = []
    for name in module_names("test_*.py"):
        try:
            with open(os.path.join(HERE, name + ".py"), "r", encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            continue
        if self_test_marker_comment_line(text) is not None:
            found.append(name)
    return found


def self_test_marker_entry_of(name):
    """这个模块源码里那句 marker 的被测入口；没有 marker => None。"""
    try:
        with open(os.path.join(HERE, name + ".py"), "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return None
    return self_test_marker_entry(text)


def self_test_registry_problems():
    """自检登记表与模块源码里的标记**双向**判：漏登记 / 多登记 / 被测入口为空，三者都红并点名。

    与 registry_problems() 并列（那张判的是「模块真实存在 + 理由非空」），这一张判的是
    「哪些模块算自检」这件事本身：带标记的集合 == SELF_TEST_ONLY 的键集，且每个标记里的
    被测入口非空。它进 whole_run() 开头（任何模块跑之前，rc=2），façade 也能直接调。
    """
    problems = []
    for name in sorted(SELF_TEST_ONLY):
        if not os.path.isfile(os.path.join(HERE, name + ".py")):
            problems.append("%s: tests/%s.py does not exist (every module in the registry has to really exist)"
                            % (name, name))
        if not str(SELF_TEST_ONLY[name] or "").strip():
            problems.append("%s: the reason is empty (every self-test module has to say what it judges and why it is expensive)"
                            % name)
    entries = dict((name, self_test_marker_entry_of(name)) for name in declared_self_test_modules())
    for name in sorted(entries):
        if name not in SELF_TEST_ONLY:
            problems.append("%s: its source carries the %s marker but the registry does not name it (a self-test"
                            " module that is not registered would silently land in the fast tier)"
                            % (name, SELF_TEST_MODULE_MARK))
    for name in sorted(SELF_TEST_ONLY):
        if name not in entries:
            problems.append("%s: the registry names it but its source carries no %s marker (the marker is what"
                            " makes it self-declare; without it the registry entry rots silently)"
                            % (name, SELF_TEST_MODULE_MARK))
        elif not str(entries[name] or "").strip():
            problems.append("%s: its %s marker names no entry under test (it has to say tests/run_all.py /"
                            " mise run test / mise run build)" % (name, SELF_TEST_MODULE_MARK))
    return problems


def module_names(pattern):
    """一个 pattern 收集到的模块名（`|` 分隔的几段是并集，重名的模块只算一次）。

    给进来的应当是 normalize_pattern() 之后的那一个（没写 `.py` 的段已经补齐）；这里仍然只认
    `.py` 结尾的文件，与 unittest 的 discover 同一口径。
    """
    names = set()
    for segment in pattern_segments(pattern):
        for path in glob.glob(os.path.join(HERE, segment)):
            if not os.path.isfile(path) or not path.lower().endswith(".py"):
                continue
            name = os.path.splitext(os.path.basename(path))[0]
            if name.startswith("_"):
                continue
            names.add(name)
    return sorted(names)


def tier_modules(pattern, tier):
    """这一档收集哪些模块：档声明里那几张组表的并集。

    REST_GROUP 是其中一个**组**（不是表）：它 = 「不属于 TIER_SCOPE 里出现过的任何一张具名表
    里的那些模块」——只有把 REST_GROUP 写进某一档的组表里，那一档才收它们。于是三档是：
    快档 = rest、全量档 = rest + 重的、自检档 = 自检那一张表（**不收 rest**，它不是「另外几档的
    补集」，而是自己那一小撮）；往表里加东西时那些模块自动从 rest 里移出去。
    """
    names = module_names(pattern)
    named = set()
    for _name, groups, _hint in TIER_SCOPE:
        for group in groups:
            if group != REST_GROUP:
                named.update(group)
    wanted = ()
    for name, groups, _hint in TIER_SCOPE:
        if name == tier:
            wanted = groups
            break
    picked = set()
    for group in wanted:
        if group == REST_GROUP:
            picked.update(name for name in names if name not in named)
        else:
            picked.update(name for name in names if name in group)
    return [name for name in names if name in picked]


def uncollected_buckets(pattern, tier):
    """-> [(档名, [模块名...], 命令)]：排在 tier 之后的档里、本次没收集到的那些模块。

    桶 = 那个档收集的（按 pattern 过滤）减去本次收集的（按 pattern 过滤）；空桶不进结果
    （它不是一句空话）。顺序 = TIER_SCOPE 的顺序，也就是射程自报的顺序。

    自检档**不报射程**（显式窄跑）：它没有「没收集的声明过的档」可报，返回空表。
    """
    if tier == TIER_SELF:
        return []
    collected = set(tier_modules(pattern, tier))
    buckets = []
    seen = False
    for name, _tables, hint in TIER_SCOPE:
        if name == tier:
            seen = True
            continue
        if not seen:
            continue
        bucket = [module for module in tier_modules(pattern, name) if module not in collected]
        if bucket:
            buckets.append((name, bucket, hint))
    return buckets


def buckets_text(pattern, tier, counts, with_modules=False):
    """桶句的拼字符串**只有一处**（三个使用点都读它，不再各自硬编码档名）。

    用例数由调用点用 count_worker() 数好交进来（今天的 hidden_cases 就是这么来的）——
    三个使用点各数一遍就一定会漂。
    """
    parts = []
    for name, modules, hint in uncollected_buckets(pattern, tier):
        where = " (modules: %s)" % ", ".join(modules) if with_modules and modules else ""
        cases = sum(counts.get(module) or 0 for module in modules)
        parts.append("%s tier %s%s (run them with: %s)" % (name, case_count(cases), where, hint))
    return "; ".join(parts)


def run_label(args):
    """跑标签：pattern 覆盖时是 "pattern"，否则是档名。

    同一个标签用在结果文件名、[RUN] tier=、[INFO] tier=、record_run(tier=) 与短路路径
    的同名键 —— 读结果文件与 stdout 的人要看得出这次收集集是档跑还是 pattern 跑。
    """
    return "pattern" if args.pattern is not None else args.tier


def reports_scope(args):
    """射程自报按模式分：档跑（fast / full）报未跑句；自检档与 pattern 覆盖是显式窄跑，不报。

    理由（ADR-0028）：全量档的绿会被读成「产品验过了」，所以它必须报射程；自检档与
    pattern 的绿只被读成「这一小撮过了」，报射程是噪声。
    """
    return args.pattern is None and args.tier != TIER_SELF


def module_suite(name):
    return unittest.defaultTestLoader.discover(HERE, pattern=name + ".py", top_level_dir=HERE)


def iter_cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            for case in iter_cases(item):
                yield case
        else:
            yield item


def case_name(case):
    ident = getattr(case, "id", None)
    if callable(ident):
        try:
            return ident()
        except Exception:      # noqa: BLE001 —— 判据自己的 id() 不该把整跑带崩
            pass
    return str(case)


def is_subtest(case):
    """unittest 的**子测试**对象（`with self.subTest(...)` 里的那一条）。

    按类名与模块名认它：`unittest.case._SubTest` 从来不是公开 API，但 import 一个私有名字比认这个
    形状更不稳；它的形状（一个 test_case + 一段描述）十多年没变过。

    认不出来**也不会静默**：判决会落在一个不是用例的名字上，那一块的结论于是作废并点名
    （run_all_report.unattributed_verdicts），而不是记在「查不到的用例 = 通过」上。
    """
    cls = type(case)
    return cls.__name__ == "_SubTest" and getattr(cls, "__module__", "") == "unittest.case"


def subtest_of(case):
    """-> (这条判决属于**哪条用例**, 它是哪一个子测试)，不是子测试时给 None。

    `result.failures` / `errors` / `skipped` 里装的可能是子测试对象，而它的 id() 是「外层用例名 +
    子测试描述」（例如 `...test_a (i=2)`）：那个名字**不在收集名单里**。按名字查判决的那一层
    （[CASE] 行与 [RUN] 的五个计数）于是把它记成「没有判决的用例 = 通过」，一条真的失败从账上
    消失、只留在转录的 [FAIL] 行里。判决归外层用例，子测试的描述留在同一行的理由里。
    """
    if not is_subtest(case):
        return None
    owner = case_name(case.test_case)
    ident = case_name(case)
    return owner, (ident[len(owner):].strip() if ident.startswith(owner) else ident)


def class_id(case):
    """unittest 认一个类的那个名字（与 `unittest.util.strclass` 同一个形状：模块名 + 限定名）。

    类级判决的 holder 里装的就是它（`setUpClass (mod.Class)`），所以那一层的判决要按名字对回
    它管的那几条用例。
    """
    cls = type(case)
    return "%s.%s" % (getattr(cls, "__module__", ""),
                      getattr(cls, "__qualname__", getattr(cls, "__name__", "?")))


def holder_cases(case, cases):
    """一条**类 / 模块级**判决管着哪些用例 -> 那几条用例名；不是这种判决、或者一条都对不上时给 None。

    unittest 把 `setUpClass` / `setUpModule` 的结论也当一条判决交回来（`setUpClass (mod.Class)`
    这种 holder）：它既不是用例也不是子测试，管的是那一层的**所有**用例（那一层整个没跑）。一条用例
    的判决要落在它自己那一行上，所以这里把它摊成那一层每条用例各一条 —— 否则那些用例在 [CASE] 行上
    看起来像「通过了」，而「缺件」这件事于是变成绿。

    cases 是这一块**交回来的**那些用例（名字 + 类名，见 run_all_worker）。一条都对不上时给 None：
    落不到任何用例上的判决要走「这一块的结论作废」那条路，账不许把它悄悄丢掉。
    """
    if isinstance(case, unittest.TestCase):
        return None
    method, _, tail = case_name(case).partition(" (")
    parent = tail[:-1] if tail.endswith(")") else tail
    if method == "setUpModule":
        owners = [name for name, _class_of in cases]
    else:
        owners = [name for name, class_of in cases if class_of == parent]
    return owners or None


def case_count(n):
    """The count word: 1 case is singular, everything else is plural (the report lines are an
    English contract, so the count has to read back correctly)."""
    return "1 case" if n == 1 else "%d cases" % n
