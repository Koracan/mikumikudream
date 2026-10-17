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

#   窗口那一侧的账（预算表 / 留下的理由 / 搬走的那批 / 类别词表，连同判它们的那条判定）住在同层的
#   tests/window_ledger.py：账本身几百行，与这一层其余的部分没有关系。这里把名字**再导出**一次，于是
#   既有读者（run_all / 报告层 / 判据）一行都不用改，而那张账只有一份定义。
from window_ledger import (  # noqa: E402,F401 —— 再导出，本层不直接读它们
    COLD_START_COMMAND_SAMPLE,
    WINDOW_BINARY_NAME,
    WINDOW_COLD_START_BUDGETS,
    WINDOW_HOST_CLASSES,
    WINDOW_HOST_REASONS,
    WINDOWLESS_HOST_MODULES,
    WINDOW_MODULE_MARK,
    declared_window_modules,
    host_distribution_problems,
)


def declared_perf_target(tier):
    """**这一档**的块目标时长（秒）：档名到那张表里取一格。

    表里没有的档名（假仓库夹具往档声明里插进来的那种）拿**最紧**的一格：提示多响一次无害，
    松掉就会把一块已经长得很长的块藏起来。
    """
    target = PERF_TARGETS_BY_TIER.get(tier)
    return float(min(PERF_TARGETS_BY_TIER.values()) if target is None else target)


def perf_override():
    """环境覆盖口子给的那个数 —— **只有它真的生效时**才是它。

    没给、写得坏（不是数）、或者 ≤ 0 一律当作没给：提示门槛坏掉不许把整跑带崩，也绝不许让它
    悄悄变成「永不超」。头部那一格与每条 [PERF] 行的尾巴读的都是这一个判断，所以写坏的值不会
    冒名说「被口子改过」。
    """
    raw = os.environ.get(PERF_TARGET_ENV)
    if not raw:
        return None
    try:
        given = float(raw)
    except (TypeError, ValueError):
        return None
    return given if given > 0.0 else None


def perf_target(tier):
    """**这一档**块的目标时长（秒）：生效值 = 口子给的值，否则是这一档自己那一格声明。

    tier 是这一趟**实际收集用的档位**（run_all 的 args.tier）—— pattern 窄跑也走这一条路，
    不另立一套规则。目标只是**提示**：超了出一行 [PERF]，不改退出码、不改判决。
    """
    override = perf_override()
    return override if override is not None else declared_perf_target(tier)


def perf_target_note():
    """生效值是谁给的：被口子改过就是那个口子的名字，否则 None（头部与 [PERF] 行读同一份）。"""
    return None if perf_override() is None else PERF_TARGET_ENV


def perf_target_text(tier):
    """头部那个 perf-target 键的值：**这一档的生效值**，以及它从哪来（被口子改过就说清是谁改的）。"""
    if perf_target_note() is None:
        return "%gs" % perf_target(tier)
    return "%gs (overridden by $%s)" % (perf_target(tier), PERF_TARGET_ENV)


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
    "test_run_all_result_file_header": "the shape and the identity of the very run that leaves a reading: the header cells and the verdict"
        " cell, the label and the scope a run reports for its own mode, the table of what that run produced (green / product-red /"
        " no-verdict), the identity that header records (which tree, which commit, dirty or not, stale or not), and the account the module"
        " and block records carry -- each criterion really runs the whole runner on a fake repo and reads the two files it wrote. It was"
        " split out of test_run_all_result_file because the two halves together no longer fit the 1500-line limit, and the two of them share"
        " one fixture module (tests/run_all_result_file_support.py). It judges the repository's non-product half (the runner itself), so it"
        " belongs to the self-test tier and not to the fast one",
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
    "test_tools_mise_clean": "mise run clean's own contract: the whitelist itself (which entry stays and which one is"
        " deleted), the dry-run default and its two safety gates, plus the old orphan windows of one tree -- every"
        " criterion really runs that entry point on a fake repo (a fake .dsh/ and build/), and the orphan-window half"
        " reads this machine's own process table. Deleting the wrong path is not a price the default pre-commit action"
        " should pay to notice, and what it judges is the test machine (the entry points), not the product: like"
        " mise run build and mise run test, that entry point changes deliberately and at low frequency",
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
    "test_readings_report_writers": "the writing side of the result files: a reading has to answer for its own identity (which tree,"
        " which commit, dirty or not) from that reading's own tree, the compare contract has to be one declaration rendered two ways,"
        " the module and block records have to be the very cells the reader prints, and the last line of a tier run -- the entry point"
        " prints the answer the reader gave. It was split out of test_readings_report because the two halves together no longer fit the"
        " 1500-line limit, and the two of them share one fixture module (tests/readings_report_support.py). It judges the repository's"
        " non-product half (the readings machine), so it belongs to the self-test tier and not to the fast one",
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
#: 为什么是 360 s（**实测锚**，不是估的）：一趟**绿的**快档里最重的那一个块是 119.6 s —— 模块
#: test_02_vendor_verify（12 条用例，整块），所以 360 s 是它的 3.0 倍。同一个块在另一趟里读到 77.3 s
#: （那一趟不绿），这正是时长**随负载走**的现场，所以上面这个数只用来定这道界的**量级**：任何判据都
#: 不许拿它当读数（ADR-0043）。全量档那一档的最重块是 test_86_deterministic_relink 的 266.6 s
#: （一次全量档观测）⇒ 360 s 对它只剩 1.35 倍余量：机器再慢一点就会把一个没死的块当成停滞杀掉。
#: 它判的是「有没有新块启动」，所以并行带来的膨胀与它无关；外部程序的
#: 争夺它管不了（best effort）。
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

#: 块的**目标时长**（秒，**按档**：一处声明，整跑只问这一格）与它的**环境覆盖口子**（与
#: STALL_TIMEOUT_ENV 同类：判据要把它调小才测得了 PERF，**不许**为了测它真睡一分钟）。这一档的
#: 生效值回显在结果文件头（perf-target 键）与每条 [PERF] 行的尾巴上。
#:
#: 这条通道有两个生产者，都是**提示**（不改退出码、不改判决、不改冷启预算，也不给任何模块开口子）：
#:
#:   * **超目标的块**一行（量的是尾巴：哪一块超了，于是该拆 / 该搬）；
#:   * **整趟的工作量**一行，紧排在 [RUN] 后面（量的是总量：这一趟多少块、多少工作量，除以并行度
#:     之后墙钟至少是多少）。尾巴与总量分开说，是因为快档的墙钟通常被总量顶住 —— 把一块 76 s 的块
#:     搬去全量档省的只是 76 / j 秒，只看尾巴那一行读不出这个数。
#:
#: 两行都只在结果文件里；stdout 只在既有的 [INFO] 行报**块那一行**的数量 —— 明细不能上 stdout（有一
#: 条判据钉着「除汇总行外只允许 [FAIL] / [ERROR] / [UNKNOWN] 行」），而计数也进不了 [RESULT]：那一行
#: 必须与并行度逐字相同，而 PERF 的条数随负载浮动。
#:
#: 这三个数只是**提示门槛**，不是判据：快档是日常那一圈（一块的目标是一分钟），全量档把重的
#: 那些模块也收进来（两分钟）。自检档收的是测试机器自己那一小撮判据（整跑、读数机器、mise
#: 任务），它们每一条都要起真的进程与真的整跑，量与全量档同级，所以同一个两分钟。docs 里不写
#: 秒数。
PERF_TARGET_ENV = "MMDM_TEST_PERF_TARGET"
PERF_TARGETS_BY_TIER = {
    TIER_FAST: 60.0,
    TIER_FULL: 120.0,
    TIER_SELF: 120.0,
}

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


#: 模块源码里那一句「本模块判的是测试/构建入口机器本身」的标记（注释形式，与上面两句同族）。
#: 形状：`# SELF-TEST-MODULE: <被测入口> -- <它判哪一面>`，被测入口是 tests/run_all.py /
#: mise run test / mise run build 三者之一。它与 SELF_TEST_ONLY 那张表**双向**判
#: （漏登记 / 多登记 / 被测入口为空都红并点名，见 self_test_registry_problems()）。
SELF_TEST_MODULE_MARK = "SELF-TEST-MODULE:"


def cpu_count():
    return os.cpu_count() or 1


def default_jobs():
    return max(1, min(cpu_count(), DEFAULT_JOBS_CAP))


def registry_problems(table):
    """名单里每条都要真的对得上一个模块，且理由非空。"""
    problems = []
    for name in sorted(table):
        if not os.path.isfile(os.path.join(HERE, name + ".py")):
            problems.append("%s: tests/%s.py does not exist (every module in the registry has to really exist)" % (name, name))
        if not str(table[name] or "").strip():
            problems.append("%s: the reason is empty (every exclusion has to say why it is excluded)" % name)
    return problems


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
