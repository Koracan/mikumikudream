#!/usr/bin/env python3
import ast
import glob
import json
import os
import re
import sys
import time
import unittest

import tmp_root

from not_judged import NotJudged  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

from window_ledger import (  # noqa: E402,F401
    COLD_START_COMMAND_SAMPLE,
    MODULES,
    WINDOW_BINARY_NAME,
    WINDOW_BINARY_NAMES,
    WINDOW_COLD_START_BUDGETS,
    WINDOW_HOST_CLASSES,
    WINDOW_HOST_REASONS,
    WINDOWLESS_HOST_MODULES,
    WINDOW_MODULE_MARK,
    declared_window_modules,
    host_distribution_problems,
)

if MODULES not in sys.path:
    sys.path.insert(0, MODULES)


def declared_perf_target(tier):
    target = PERF_TARGETS_BY_TIER.get(tier)
    return float(min(PERF_TARGETS_BY_TIER.values()) if target is None else target)


def perf_override():
    raw = os.environ.get(PERF_TARGET_ENV)
    if not raw:
        return None
    try:
        given = float(raw)
    except (TypeError, ValueError):
        return None
    return given if given > 0.0 else None


def perf_target(tier):
    override = perf_override()
    return override if override is not None else declared_perf_target(tier)


def perf_target_note():
    return None if perf_override() is None else PERF_TARGET_ENV


def perf_target_text(tier):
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
        if isinstance(err[1], NotJudged):
            self.not_judged.append((test, err[1]))
            return
        super().addError(test, err)

    def addSubTest(self, test, subtest, err):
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
    guarded = []
    for group in suite:
        cases = iter_cases(group) if isinstance(group, unittest.TestSuite) else [group]
        for case in cases:
            guarded.append(EnvironmentBoundarySuite(case, module_label([case])))
    return unittest.TestSuite(guarded)



FULL_TIER_ONLY = {
    "test_36_deterministic_relink": "[slow] really link the same target twice: a cold build of the probe + a relink after deleting only the exe (each one"
        " contains a full link.exe; measured in minutes per module, so it cannot hold the fast tier's 60 s block target and needs no portable"
        " artifact at all); the cheap half of the shape is in test_35_link_determinism_flag.py",
    "test_08_qt_whitelist": "[portable] reconciles the Qt files in the package against the windeployqt candidates: the evidence is the packaged artifact, which only matters at release time",
    "test_09_crt_app_local": "[portable] the package may hold exactly one vcruntime: the evidence is the packaged artifact, same family as the one above",
    "test_11_portable_package": "[portable] whole-package acceptance: unpack, manifest, run the exe inside the package -- this one is part of the release action",
    "test_34_packaged_api_doc": "[portable] the Python API document in the package and the whitelist of the text shipped with it: the evidence is the packaged artifact (and the exe inside it has to be run once)",
    "test_48_the_artifact_claims_no_test_injection": "[portable] it judges the bytes of the three delivered artifacts, one of them from the"
        " portable build: without that artifact its six cases would skip, and a silent skip turns the whole class of coverage into"
        " zero, so it goes into the full tier together with the other packaging criteria (and the missing artifact is a"
        " failure there, not a skip)",
    "test_37_control_port_notices_in_the_package": "[portable] the control-port section of the README inside the package against the notice ids the criteria declare (the"
        " section is generated from the packaged UI catalog): the evidence is the **packaged artifact**; in the fast tier it would make the whole run package first and build the portable binary first, every single time, "
        "while this one judges the release artifact, so it goes into the full tier together with the other packaging criteria",
    "test_16_packaged_acceptance_extended": "[portable] the faces of package acceptance: the window path of the new entry name, the document inside the package and that exe's exit codes, "
        "reconciled both ways, a control port that really connects in a sanitized environment, and an agent that drives that same window through the package's own mcp shims in one too "
        "(each one starts the exe inside the package, the most expensive tier); "
        "the evidence is the **packaged artifact**, so it goes into the full tier together with the other packaging criteria",
    "test_17_packaged_menu_row": "[portable] one real menu row of the window program inside the package, with its dialog answered by the helper's own seam, "
        "and the same row on the dev build beside it: the claim is that the packaged row leaves the same session and the same project file behind, so the "
        "evidence is the packaged artifact and the two arms start one window each; it goes into the full tier together with the other packaging criteria",
    "test_130_the_plugins_reach_the_package": "[portable] the plugins inside the package and the window program that reads them there: the package tree, "
        "the manifest entries and the two starts (a portable copy and a copy whose data root is the user directory) all need the artifact the "
        "packaging stage produces, so it goes into the full tier together with the other packaging criteria",
}

SELF_TEST_ONLY = {
    "test_59_run_all_blocks": "tests/run_all.py's own block mechanism: the adversarial half of  -- 31 criteria that each really run the"
        " whole runner on a fake repo (bad declarations, drift, crash / stall inside one block, cross-block budget); measured at -j 8 on"
        " 2026-10-05 it held the critical path (188.2 s / 189.6 s with it in the fast tier vs 152.2 s / 150.9 s without). The happy path"
        " stays judged in the fast tier by the modules that really declare blocks",
    "test_60_run_all_cold_start_budget": "tests/run_all.py's window cold-start budget: the count is really counted in the worker (on the"
        " subprocess.Popen seam) and compared against the table, so judging it needs real window processes (mmdm_gui.exe) launched and"
        " counted -- and the budget table itself is two-way judged",
    "test_61_run_all_foreign_binary": "tests/run_all.py's foreign-binary watch: a module that executes a binary which is not a target of this"
        " configuration has its verdict voided, so judging it needs a leftover exe from another configuration and real runs that execute it",
    "test_62_run_all_lock": "tests/run_all.py's whole-run lock: two whole runs in one checkout share .tmp/test-tmp/<module>/, so judging the"
        " lock needs a second whole run started (and not finished) in the same checkout",
    "test_64_run_all_parallel": "tests/run_all.py's parallelism: the same batch of cases has to really run twice (j=1 and j=N) and be compared"
        " case by case before anything can be compared",
    "test_65_run_all_perf": "tests/run_all.py's PERF channel: blocks over the target duration are only recorded when they really exceed it, so"
        " judging the channel needs blocks that really run long (the target is overridable by an env knob so the criterion does not have to"
        " sleep for real)",
    "test_66_run_all_prestage": "tests/run_all.py's shared packaging prestage: the package is built exactly once and the consumers only read it,"
        " so judging it needs a real pack (mise run pack, minutes)",
    "test_67_run_all_result_file": "tests/run_all.py's result file shape: one line per case with a stable prefix and a really measured elapsed,"
        " plus a machine-readable twin from the same recorder -- each criterion really runs the whole runner on a fake repo and reads the"
        " file it wrote",
    "test_68_run_all_result_file_header": "the shape and the identity of the very run that leaves a reading: the header cells and the verdict"
        " cell, the label and the scope a run reports for its own mode, the table of what that run produced (green / product-red /"
        " no-verdict), the identity that header records (which tree, which commit, dirty or not, stale or not), and the account the module"
        " and block records carry -- each criterion really runs the whole runner on a fake repo and reads the two files it wrote. It was"
        " split out of test_67_run_all_result_file because the two halves together no longer fit the 1500-line limit, and the two of them share"
        " one fixture module (tests/run_all_result_file_support.py). It judges the repository's non-product half (the runner itself), so it"
        " belongs to the self-test tier and not to the fast one",
    "test_69_run_all_skip_path": "tests/run_all.py's skip contract: a missing thing has to skip loudly with every path it searched and the"
        " fetch-back command, so judging it needs a real checkout with a missing portable build (and a nested runner in the same checkout"
        " for the skip-path family)",
    "test_70_run_all_stale_guard": "tests/run_all.py's stale-binary guard: it has to walk the build graph (ninja -t inputs + -t deps, thousands"
        " of nodes) before it can judge anything",
    "test_71_run_all_stall": "tests/run_all.py's stall detector -- the **only** anti-hang bound left: the timer's reset condition (a new"
        " block start, and nothing else) and the trip (nothing started for 360 s => every block still running is killed and every case in"
        " those blocks is undetermined) are judged with a clock the criterion supplies itself, so this criterion reads no time and waits"
        " for no 360 s; on top of that one control arm really runs the whole runner on a fake repo (16 declared blocks at -j 4) to show"
        " the bound does not misfire on an ordinary split run. It judges the repository's non-product half (the runner itself), so it"
        " belongs to the self-test tier",
    "test_72_run_all_subtree": "tests/run_all.py's block subtree: a killed run has to take the windows it started with it (they hold"
        " build/mmdm_gui.exe open, so the next mise run build dies with LNK1104, and a window nobody meant to run can stand in"
        " the way of a criterion). Judging it needs a real window process started by a block, a real whole run killed, and the"
        " process table looked at afterwards -- and the criterion reads no time, sets no bound and does not retry: a survivor"
        " says so itself through the pipe the run handed down to its blocks, and a collected subtree is what turns that pipe"
        " silent. It judges the repository's non-product half (the runner itself), so it belongs to the self-test tier",
    "test_73_run_all_tiers": "tests/run_all.py's own tier registry and the scope it reports: same family as the stale guard -- it really runs"
        " the whole runner on fake repos and on the real one (--list), and the registry is two-way judged against the markers in the module"
        " sources",
    "test_77_tools_mise_clean": "mise run clean's own contract: the whitelist itself (which entry stays and which one is"
        " deleted), the dry-run default and its two safety gates, plus the old orphan windows of one tree -- every"
        " criterion really runs that entry point on a fake repo (a fake .tmp/ and build/), and the orphan-window half"
        " reads this machine's own process table. Deleting the wrong path is not a price the default pre-commit action"
        " should pay to notice, and what it judges is the test machine (the entry points), not the product: like"
        " mise run build and mise run test, that entry point changes deliberately and at low frequency",
    "test_76_tools_mise_build": "mise run build's own contract: really run that entry point on a fake repo (one configure failure path and one"
        " build failure path); build-system changes are deliberate and low frequency, so they do not belong in the default pre-commit action",
    "test_78_tools_mise_test": "mise run test's own contract and its tier orchestration: really run the whole run on a fake repo, judging the"
        " runner's orchestration and its self-reported scope",
    "test_149_the_source_rules_name_what_they_catch": "the two directory rules of scripts/lint/source_hygiene.py,"
        " judged on made-up sources: a plus that assembles text and a closed set compared to a literal or declared as a"
        " comma run are each named with file and line; a comment, a raw string, two literals side by side, an operator+"
        " and a directory outside the rule's table are left alone; and a whole-tree scan that read almost nothing is red."
        " It judges the test machine's own rule and not a product behaviour -- no product change can turn it red -- and"
        " it is here rather than in the fast tier because what it lands is the evidence that the sweep's guard still"
        " catches what it caught on the day it was written",
    "test_148_the_json_reading_agrees_with_cpython": "the JSON case corpus and its judge: the texts the RFC 8259"
        " corners are made of, the differential judgement against CPython's json through the internal json_echo"
        " operator (the judge is an implementation that is not ours), and the stricter rows a later ticket flips from"
        " recorded to enforced refusals. What it holds is the case set and the judge themselves -- the acceptance"
        " evidence for one reading of one text -- and not a product behaviour: no product change can turn it red"
        " while the reader keeps agreeing with the judge, and the corpus is data a ticket has to be able to move. It"
        " is in the self-test tier because the corpus is the repository's own evidence and because it carries the"
        " rows that are recorded but not judged yet",
    "test_74_scratch_files_have_one_root": "the test tree's own landing discipline: the temp root (.tmp/test-tmp) has exactly one"
        " implementation and not one case lands a scratch name at the root of a build tree. It judges the **test machine** (not the"
        " product): every rule is broken on purpose in a copy of the surface (a second spelling of the root, a stray landing, a"
        " rotten exemption / build tree probe), and the full verdict needs one AST pass over tests/ + tools/ + mise-tasks/",
    "test_55_no_machine_local_paths_in_tests": "the test tree's own path hygiene: no test module may build a path out of a"
        " machine-local absolute path, and the verdict is one AST pass over tests/modules/test_*.py. It judges the test machine (how"
        " the criteria spell paths), not the product: a new criterion on the product still has to carry the same rule, so it"
        " belongs to the self-test tier and not to the fast one",
    "test_75_sha256_guard_runs_in_self_test": "the guard that keeps sha256 to one implementation (tools/common/hashing.py) really running on this tree: the verdict has to be rc=0 on the tree the runner collects, that verdict has to report its own scan surface and the exemptions it registers, and every rule it has -- an unregistered bare call, a registered count that no longer matches in either direction, a registered file that is gone -- has to be shown red on a copy. It judges the **test machine** (the non-product half: tools/ + tests/ + scripts/, the files on disk), so it belongs to the self-test tier and not to the fast one: its whole verdict is a real run of that guard over the test tree itself",
    "test_38_the_pre_commit_hook_judges_the_comments": "the comment rule the pre-commit hook carries: it judges the"
        " repository's non-product half (the hook the maintainer commits through), not the product -- every case makes its own"
        " throwaway git repository (a base commit whose header already carries a pointer, the hook installed into it, then a real"
        " git commit) and reads what that commit did: a clean commit passes silently and does not read the untouched file, a"
        " comment naming a ticket or a document pointer refuses the commit by file and line, the same words inside a string or a"
        " raw string are not comments, and a merge commit is skipped by the existing convention (remove that skip and the same"
        " merge is refused). The rule is not in any tier, so the only place it can be judged is here",
    "test_40_the_source_tree_is_formatted": "the committed src/ tree being formatted: the guard reads the blobs HEAD holds,"
        " never the working tree, so it cannot bite the one situation that is not a defect -- a file just edited and not committed"
        " yet, whose formatting the hook has not done -- and still catches the commit that bypassed the hook (--no-verify, a bot"
        " commit, content carried in by a merge). Every case drives the real clang-format: the whole committed tree (326 C/C++"
        " files under src/ today) is formatted into a copy and judged with --dry-run --Werror, a throwaway repository shows the"
        " uncommitted edit staying green and the same bytes going red once --no-verify commits them, a stub on PATH reports"
        " another version, and a HEAD with no src/ sources or an unreadable tree is a named red instead of a green. It judges the"
        " repository's non-product half (the hook's own guarantee about the tree), and the whole-tree arm is what keeps it out of"
        " the fast tier: it really runs clang-format over every committed source file, about half a minute for the module",
    "test_58_run_all_bench_machine_face": "the usage face of the bench entry (bench is the readings machine: the other half of the repository's non-product side): the name is required, one run is one item, --list is the catalogue with each item's surface and declared parameters, a parameter an item does not declare is refused by name and the declared ones are named, a core this machine does not have is refused, a finished run's record carries the item, the parameters and the core the command line gave, and an item that crashed is still a finished run (exit 0, one item record that says crashed). Every criterion drives the real entry point (mise run bench ...) and one of them really measures the tree's own item on the real assets, which is what keeps it out of the fast tier",
    "test_32_environment_boundary": "tests/run_all.py's worker environment boundary: a case that changes the environment must restore it, so"
        " judging it needs real runs that change the environment inside a worker and the boundary check that catches it",
    "test_57_readings_report_writers": "the writing side of the result files: a reading has to answer for its own identity (which tree,"
        " which commit, dirty or not) from that reading's own tree, the compare contract has to be one declaration rendered two ways,"
        " the module and block records have to be the very cells the reader prints, and the last line of a tier run -- the entry point"
        " prints the answer the reader gave. It was split out of test_56_readings_report because the two halves together no longer fit the"
        " 1500-line limit, and the two of them share one fixture module (tests/readings_report_support.py). It judges the repository's"
        " non-product half (the readings machine), so it belongs to the self-test tier and not to the fast one",
    "test_56_readings_report": "the reader of the result files (tools/readings/test_readings.py): every event is judged on fixtures this module builds"
        " itself -- an unknown kind that must survive the read, a truncated twin that may not be called green, a dead 0-case rc=1 block"
        " (shape facts only, never a flaky ruling), the header cell the writer retired, the compare contract that decides on its own what is"
        " ignored, and two trees at two commits so that the commit can only come from the reading's own tree -- plus one real mise run"
        " readings shell arm and one read-only arm (the bytes of the reading do not change). It judges the repository's non-product half"
        " (the readings machine: result files as they are read back), so it belongs to the self-test tier and not to the fast one",
    "test_39_the_source_read_audit": "the audit hook the test machine's own entry installs: a criterion that opens a"
        " file under src/ has to turn the whole run red and name the module, the file and the line, in every one of the"
        " three tiers and in a --pattern narrow run, while a criterion that reads tests/, tools/, i18n/, vendor/, build/ or"
        " a temp dir stays green. It judges the test machine itself (the hook every case now runs under), its evidence is a"
        " throwaway repository per case that really runs the whole runner, and the whole point of the hook is that it is"
        " always on -- so the half that can be judged is the half a fake repo can drive, and it belongs to the self-test"
        " tier with the rest of the fake-repo family rather than to the fast one",
    "test_63_run_all_not_judged": "the runner's own per-case 'I cannot judge this run' cell (ticket 14): a criterion that"
        " says NotJudged (the shared exception in tests/not_judged.py, which the machine half imports to catch it --"
        " criteria never import the machine half) has to land in its own cell: that one case is recorded as"
        " status=unknown carrying the criterion's whole sentence, the [RUN] five counts and cases= still close over"
        " that row, and the whole run ends **no verdict** (rc=3) through ticket 03's code table -- while a red on a"
        " case in the same run still counts as a product red (the exit may never eat a red), and a run where nobody"
        " says it stays green. It judges the repository's non-product half (the runner itself) and needs a fake repo"
        " plus a real whole run, so it belongs to the self-test tier and not to the fast one",
    "test_31_comments_carry_no_ticket_or_doc_pointer": "the comment rule the pre-commit hook carries, seen from the other side"
        " (test_38_the_pre_commit_hook_judges_the_comments judges the commits the hook refuses): every case reads this repository's own tracked text -- a doctored"
        " copy of a source file, the exemption register, the whole tree walked -- so no product change can turn it red while"
        " the repository's rule is kept. It judges the repository, not the product, so it belongs to the self-test tier and"
        " not to the fast one",
    "test_30_recorded_bytes_eol": "the bytes recorded in this repository (.gitattributes against the checked-out files,"
        " tools/audit/check_recorded_bytes_eol.py): the rules table is judged on a doctored copy of the tree and the verdict is the"
        " bytes on disk, so no product change can touch it. It judges the repository's recorded bytes, not the product, so it"
        " belongs to the self-test tier and not to the fast one",
    "test_54_fixture_channel_discipline": "the fixture generator and its register (assets/fixtures/manifest.json): the two-way"
        " invariants, the frozen historical negatives and the byte facts are all read out of that register, which the audit"
        " keeps out of the product surface by its own out-of-scope clause. It judges the test machine's fixtures, not the"
        " product, so it belongs to the self-test tier and not to the fast one",
    "test_02_local_root": "where this machine's repository root and .local assets are found (tools/common/local_root.py): the single"
        " automatic candidate, the explicit overrides and git's own answer about a linked worktree. It judges a fact about this"
        " checkout -- the roots it lands in -- not any product behaviour, so it belongs to the self-test tier and not to"
        " the fast one",
    "test_04_fixtures": "the committed samples under assets/fixtures (the register against the files both ways, the strict"
        " parsers, the spec writer's file set) plus the generator's own reading: every case reads bytes this repository ships,"
        " not a product behaviour. It judges the test machine's fixtures, so it belongs to the self-test tier and not to the"
        " fast one",
    "test_05_python_embed": "the CPython runtime this tree ships (tools/runtime/python_embed.py, the pin, the archive on disk and the"
        " layout it stages into the package): it is the toolchain this machine unpacks, not a product behaviour. It judges the"
        " test machine's interpreter, so it belongs to the self-test tier and not to the fast one",
    "test_06_python_pin": "the one CPython pin series (mise.toml, cmake, the three entry points and the interpreter running the"
        " run): the interpreter this machine resolves, not a product behaviour. It judges the test machine's toolchain, so it"
        " belongs to the self-test tier and not to the fast one",
    "test_117_the_setup_step_fetches_the_bindings": "the setup entry point's own step table and the PySide6 fetch step's skip: the order is read out of"
        " mise-tasks/setup.py --plan's own printout (the PySide6 step before Qt, Qt last), and the fetch entry is called with no"
        " platform record, so its loud [SKIP] and rc=0 are judged. It judges the repository's non-product half (the setup entry"
        " points), so it belongs to the self-test tier and not to the fast one",
    "test_07_vendor_verify": "the reference sources on this machine (tools/vendor/vendor_refs.py, the vendor tree it addresses and the"
        " verifier scripts): the skip contract, the pins and the tampered tree are all facts about this checkout. It judges the"
        " test machine's assets, not the product, so it belongs to the self-test tier and not to the fast one",
    "test_29_sha256_single_implementation": "there is only one sha256 implementation in this repository: the Python half is the"
        " guard over tools/ + tests/ + scripts/ and the C++ half is the build graph's link set (which target compiles the unit,"
        " which target links it). It judges the source tree and the build graph, not a product behaviour, so it belongs to the"
        " self-test tier and not to the fast one",
    "test_33_engine_math_single_implementation": "the engine maths having one home: which target compiles the double-precision"
        " unit, that every src/physics source is compiled by exactly one target, and that every reader of that header carries"
        " the link edge. It judges the source tree and the link set, not a product behaviour, so it belongs to the self-test"
        " tier and not to the fast one",
    "test_35_link_determinism_flag": "the deterministic-link flag on the real build graph (build/build.ninja and"
        " CMakeFiles/rules.ninja): every link edge, the two exes and the doctored-graph arms are read out of that file. It"
        " judges the build graph, not a product behaviour, so it belongs to the self-test tier and not to the fast one -- the"
        " same reason test_29_sha256_single_implementation and test_33_engine_math_single_implementation move, and the spotcheck named it too",
    "test_20_saba_harness_recipe": "the build script's own fetch chain (tools/vendor/saba_harness, tools/vendor/verify_saba_harness.py,"
        " mise-tasks/fetch_saba_harness.py and vendor_refs): which recipe files are tracked, that the verifier is green on this"
        " machine, and that a doctored deployment is refused. It judges the build scripts and this machine's deployment, so it"
        " belongs to the self-test tier and not to the fast one",
    "test_12_oracle": "the H2 collector and comparator (scripts/mmd_oracle_collect.py, scripts/h2_compare.py) driven with a"
        " fake export double: the JSONL and provenance cells the collector writes, and the comparator's own output over that"
        " same run. Every case runs those scripts and reads the files they write, so the object under test is the recorder,"
        " not the product",
    "test_13_oracle_vertices": "the same recorder's default configuration: the two files it writes and the fact that its"
        " provenance carries no vertices cell (the vertex stream is a separate face). It runs the collector script against a fake"
        " matrix double, so it judges the recorder, not the product",
    "test_21_collect_semantics": "the provenance cells the collector writes (kind, mode, switches, units, the path it read,"
        " its exit codes), judged on the bytes it leaves on disk against a fake export double: it judges the recorder script,"
        " not the product",
    "test_23_append_fixture_shape": "the declared shape of the append fixture (assets/fixtures/append-keys.pmx and .vmd):"
        " an independent byte reader reads the parent bone, the rotation child and the translation child. It judges the"
        " fixture's shape, not the product",
    "test_25_near_reach_motion": "the reach of the near-reach motion on the model it was written for"
        " (assets/fixtures/single-leg-ik.pmx with two motions and one camera key): the arithmetic is over committed bytes, so"
        " it judges the fixture, not the product",
    "test_27_fixture_shape": "the declared shape of every fixture (assets/fixtures, read with the independent byte reader"
        " tests/fixture_bytes.py): it judges the sample a case needs to exist, not the product",
    "test_53_c3c5_collect_assets": "the samples collected for the append-translate, deform-after-physics, sdef and pendulum"
        " cases (assets/fixtures): an independent PMX/VMD walker reads each one to the end, so it judges the shipped bytes",
    "test_131_the_typing_switches_to_english": "the input switch the harness puts around real-key typing"
        " (win32.english_input): it really moves this thread's layout to English (or closes its IME and verifies"
        " that) and puts the layout and the IME back on the way out, a second and a nested call leave the thread"
        " where the first one found it, and a thread whose input cannot be made English raises by name instead of"
        " letting the caller type garbage. Every case creates a hidden window of its own thread, so it judges the"
        " test machine's input layer, not the product, and it belongs to the self-test tier and not to the fast one",
    "test_123_the_project_case_records_the_project": "the harness's project case, judged where no MMD is needed: the"
        " argument gate of the run entry (a project beside a model pair or a generated fixture is refused by name and leaves"
        " no run behind, a project alone passes that gate) and the input record a project spec hands to run.json and to the"
        " collector config (the project path and its sha256 in place of a model and a motion, on a fake install that is"
        " deployed to and restored byte for byte). It judges the repository's non-product half (the MMD driver of the test"
        " machine), so it belongs to the self-test tier and not to the fast one",
}


PACKAGE_STAGE_CONSUMERS = {
    "test_08_qt_whitelist": "it reconciles the Qt files in the package against the windeployqt candidates",
    "test_37_control_port_notices_in_the_package": "it judges the control-port section of the README inside the package: the evidence is the "
        "**packaged artifact** (that section is rendered by the packaged binary's own --help)",
    "test_09_crt_app_local": "it judges that the package may hold exactly one vcruntime; the evidence is the packaged artifact",
    "test_11_portable_package": "it accepts the whole package: unpack, manifest, run the exe inside the package",
    "test_34_packaged_api_doc": "the Python API document inside the package: it judges \"document == the packaged window program's --api-json\""
        "plus the two-way whitelist of the text shipped with it; the evidence is the packaged artifact (and the packaged exe has to run once)",
    "test_48_the_artifact_claims_no_test_injection": "it reads the bytes of the three delivered artifacts, the portable"
        " one included, so the packaging stage has to put them there first",
    "test_16_packaged_acceptance_extended": "the faces of package acceptance: the window path of the new entry name, the rendering in a sanitized environment using the packaged "
        "UI catalog, a control port that really connects in a sanitized environment, and an agent driving that window through the package's own mcp shims -- every one of them has to **start the packaged exe** (the evidence is the packaged artifact)",
    "test_17_packaged_menu_row": "the menu row it triggers is the package's own (the script, the catalog and the dialog helper all come out of the package), "
        "and the dev build is run beside it, so the packaging stage has to put that artifact there first",
    "test_130_the_plugins_reach_the_package": "the plugin row it reads belongs to the window program inside the package (the host, the plugin and its "
        "catalog all come out of the package), and the two arms resolve two data roots for that program, so the packaging stage has to put the artifact "
        "there first",
}

TIER_FAST = "fast"
TIER_FULL = "full"
TIER_SELF = "self-test"

FAST_TIER_HINT = "mise run test"
FULL_TIER_HINT = "mise run test --tier full"
SELF_TIER_HINT = "mise run test --tier self-test"

REST_GROUP = "rest"
TIER_SCOPE = (
    (TIER_FAST, (REST_GROUP,), FAST_TIER_HINT),
    (TIER_FULL, (REST_GROUP, FULL_TIER_ONLY), FULL_TIER_HINT),
    (TIER_SELF, (SELF_TEST_ONLY,), SELF_TIER_HINT),
)
TIERS = tuple(name for name, _tables, _hint in TIER_SCOPE)

DEFAULT_PATTERN = "test_*.py"

PATTERN_SEPARATOR = "|"

NARROW_PATTERN_EXAMPLE = "*_run_all_*.py"


def pattern_segments(pattern):
    return [segment for segment in pattern.split(PATTERN_SEPARATOR) if segment]


def normalize_pattern(pattern):
    if pattern is None:
        return None
    return PATTERN_SEPARATOR.join(
        segment if segment.lower().endswith(".py") else segment + ".py"
        for segment in pattern_segments(pattern))


def default_pattern_verdict(given, normalized, checked_at):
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


DEFAULT_JOBS_CAP = 12

STALL_TIMEOUT_ENV = "MMDM_TEST_STALL_TIMEOUT"
STALL_TIMEOUT_SECONDS = 360.0


def stall_timeout():
    try:
        given = float(os.environ.get(STALL_TIMEOUT_ENV, STALL_TIMEOUT_SECONDS))
    except (TypeError, ValueError):
        return float(STALL_TIMEOUT_SECONDS)
    return given if given > 0.0 else float(STALL_TIMEOUT_SECONDS)


def stall_timeout_text():
    override = os.environ.get(STALL_TIMEOUT_ENV)
    if override:
        return "%gs (overridden by $%s)" % (stall_timeout(), STALL_TIMEOUT_ENV)
    return "%gs" % stall_timeout()

PERF_TARGET_ENV = "MMDM_TEST_PERF_TARGET"
PERF_TARGETS_BY_TIER = {
    TIER_FAST: 60.0,
    TIER_FULL: 120.0,
    TIER_SELF: 120.0,
}

RUN_EXIT_OK = 0
RUN_EXIT_PRODUCT_RED = 1
RUN_EXIT_REFUSED = 2
RUN_EXIT_NO_VERDICT = 3


FOREIGN_ENV = "MMDM_TEST_FOREIGN_BINARIES"
PACK_COMMAND_ENV = "MMDM_TEST_PACK"
PACKAGE_ARCHIVE_ENV = "MMDM_TEST_PACKAGE_ARCHIVE"
PACKAGE_STAGE_ENV = "MMDM_TEST_PACKAGE_STAGE"

RUN_LOCK_PATH = os.path.join(tmp_root.TEST_TMP, "run-all.lock")
RUN_LOCK_ENV = "MMDM_TEST_RUN_LOCK"

RESULTS_DIRNAME = os.path.join("build", "test-results")
STAGE_MARK = "[STAGE]"

COMPARE_CONTRACT = {
    "ignore": {
        "header": True,
        "elapsed": ["run", "block", "case"],
        "block_rows": True,
        "skip_census_lines": True,
        "ran_lines": True,
    },
    "equivalent": {"how": "line-for-line equivalent", "order": "sorted by module name"},
}

COMPARE_MARKS = {"run": "RUN", "block": "BLOCK", "case": "CASE"}


def compare_note(contract=None, equivalent=None):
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
    contract = COMPARE_CONTRACT if contract is None else contract
    body = dict(contract)
    body["note"] = compare_note(contract)
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"))


COMPARE_NOTE = compare_note(COMPARE_CONTRACT)
COMPARE_CELL = compare_cell(COMPARE_CONTRACT)

SCENE_DIRNAME = "run-all"

SCENE_NAME_UNSAFE = re.compile(r"[^0-9A-Za-z_.-]")


def scene_token(text):
    return SCENE_NAME_UNSAFE.sub("_", str(text or "")) or "_"


def scene_dir():
    return tmp_root.tmp_dir(SCENE_DIRNAME)


def transcript_of(scene_path):
    return os.path.splitext(scene_path)[0] + ".transcript.txt"


def block_scene_paths(index, module, block, token):
    scene = os.path.join(scene_dir(), "%03d-%s-%s-%s.json"
                         % (index, scene_token(module), scene_token(block), scene_token(token)))
    return scene, transcript_of(scene)


OUTPUT_TAIL_LINES = 20
OUTPUT_TAIL_CHARS = 1200
DEAD_TRANSCRIPT_LINES = 60
DEAD_TRANSCRIPT_CHARS = 8000
BLOCK_LOG_TAIL_LINES = 12
BLOCK_LOG_TAIL_CHARS = 600


def tail_lines(text, lines=OUTPUT_TAIL_LINES):
    kept = (text or "").replace("\r\n", "\n").replace("\r", "\n").splitlines()
    while kept and not kept[-1].strip():
        kept.pop()
    return kept[-max(1, int(lines)):]


def squash_lines(lines, chars=OUTPUT_TAIL_CHARS):
    flat = " ".join(" ".join((line or "").split()) for line in lines).strip()
    if len(flat) > chars:
        return "..." + flat[-chars:]
    return flat


def read_tail(path, lines=DEAD_TRANSCRIPT_LINES, chars=DEAD_TRANSCRIPT_CHARS):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError:
        return []
    kept = tail_lines(text, lines)
    while len(kept) > 1 and len("".join(kept)) > max(1, int(chars)):
        kept.pop(0)
    return kept


SELF_TEST_MODULE_MARK = "SELF-TEST-MODULE:"


def cpu_count():
    return os.cpu_count() or 1


def default_jobs():
    return max(1, min(cpu_count(), DEFAULT_JOBS_CAP))


def registry_problems(table):
    problems = []
    for name in sorted(table):
        if not os.path.isfile(os.path.join(MODULES, name + ".py")):
            problems.append("%s: tests/modules/%s.py does not exist (every module in the registry has to really exist)" % (name, name))
        if not str(table[name] or "").strip():
            problems.append("%s: the reason is empty (every exclusion has to say why it is excluded)" % name)
    return problems


def self_test_marker_comment_line(text):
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
    comment = self_test_marker_comment_line(text)
    if comment is None:
        return None
    body = comment.split(SELF_TEST_MODULE_MARK, 1)[1].strip()
    return body.split("--", 1)[0].strip()


def declared_self_test_modules():
    found = []
    for name in module_names("test_*.py"):
        try:
            with open(os.path.join(MODULES, name + ".py"), "r", encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            continue
        if self_test_marker_comment_line(text) is not None:
            found.append(name)
    return found


def self_test_marker_entry_of(name):
    try:
        with open(os.path.join(MODULES, name + ".py"), "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return None
    return self_test_marker_entry(text)


def self_test_registry_problems():
    problems = []
    for name in sorted(SELF_TEST_ONLY):
        if not os.path.isfile(os.path.join(MODULES, name + ".py")):
            problems.append("%s: tests/modules/%s.py does not exist (every module in the registry has to really exist)"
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
    problems.extend(full_tier_class_problems())
    problems.extend(portable_tier_problems())
    problems.extend(window_budget_problems())
    problems.extend(tier_partition_problems())
    return problems


FULL_TIER_CLASSES = {
    "portable": "its evidence is a portable-build product (an exe under build/portable-build, or the package staged from it)",
    "slow": "it needs no portable product: it is simply too slow for the fast tier",
}

# 只认要盘上真产物的调用：import 与命名常量不算。
PORTABLE_PRODUCT_MODULES = ("portable_support", "check_portable", "check_portable_host", "pack_portable")
PORTABLE_PRODUCT_CALLS = (
    "require_portable_build", "portable_build_available", "portable_build_reason",
    "package", "package_once", "package_handoff", "package_paths", "pack_argv", "run_pack", "unpack_to",
    "check_tree", "check_forbidden", "check_licenses", "check_text_files", "check_required", "check_readmes",
    "check_catalog_keys", "check_api_doc", "check_skill_doc", "check_control_port_doc",
    "check_control_port_in_purified_env", "check_control_port_preference_off",
    "check_the_windowless_host_in_a_purified_env", "check_window_path", "check_window_path_entry_name",
    "packaged_api_exit", "run_window_script", "run_the_packaged_cli", "collect_the_host", "copy_package_outside",
)
PORTABLE_ABSENCE_JUDGES = {
    "test_69_run_all_skip_path": "it points the portable locator at a directory that does not exist and judges the skip"
        " contract: what it needs is the absence of those products, not the products",
}

# 起窗口程序的那三个起手：直接或经一层函数调用到就算开了一扇窗口。
WINDOW_PROGRAM_STARTERS = ("Port", "PackagedPort", "gui_environment", "run_in_the_package",
                          "packaged_api_exit")


def module_sources():
    """看模块级 AST 的调用图，而不是文本。"""
    sources = {}
    paths = glob.glob(os.path.join(MODULES, "*.py"))
    paths += glob.glob(os.path.join(HERE, "*.py"))
    paths += glob.glob(os.path.join(ROOT, "tools", "**", "*.py"), recursive=True)
    for path in paths:
        module = os.path.splitext(os.path.basename(path))[0]
        if module == "__init__":
            continue
        try:
            with open(path, "r", encoding="utf-8") as handle:
                tree = ast.parse(handle.read())
        except (OSError, SyntaxError):
            continue
        definitions = {}
        imported = {}
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                definitions[node.name] = node
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    name = alias.name.split(".")[-1] if alias.name.startswith("tools.") else alias.name.split(".")[0]
                    imported[alias.asname or name] = name
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.module == "tools" or node.module.startswith("tools."):
                    parts = node.module.split(".")
                    imported[parts[-1]] = parts[-1]
                    for alias in node.names:
                        imported[alias.asname or alias.name] = alias.name
                else:
                    for alias in node.names:
                        imported[alias.asname or alias.name] = node.module.split(".")[0]
        sources[module] = (tree, definitions, imported)
    return sources


def module_calls(node):
    for call in ast.walk(node):
        if not isinstance(call, ast.Call):
            continue
        func = call.func
        if isinstance(func, ast.Name):
            yield ("name", func.id)
        elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            yield ("attr", func.value.id, func.attr)


def module_body(sources, module, definition):
    tree, definitions, _imported = sources[module]
    return tree if definition is None else definitions[definition]


def called_definitions(sources, module, definition):
    """函数体叫到且本仓有定义的函数；名字解析只看 import。"""
    _tree, definitions, imported = sources[module]
    found = set()
    for call in module_calls(module_body(sources, module, definition)):
        if call[0] == "name":
            name = call[1]
            if name in definitions:
                found.add((module, name))
            elif name in imported and name in sources.get(imported[name], (None, {}))[1]:
                found.add((imported[name], name))
        else:
            alias, attr = call[1], call[2]
            target = imported.get(alias)
            if attr in sources.get(target, (None, {}))[1]:
                found.add((target, attr))
    return found


def window_starter_of(sources, module):
    """模块叫到的窗口起手 → 名字；没叫到 None。"""
    seen = set()
    pending = [(module, None)]
    while pending:
        item = pending.pop()
        if item in seen:
            continue
        seen.add(item)
        for call in module_calls(module_body(sources, item[0], item[1])):
            name = call[1] if call[0] == "name" else call[2]
            if name in WINDOW_PROGRAM_STARTERS:
                return name
        pending.extend(called_definitions(sources, item[0], item[1]))
    return None


def portable_helpers_of(sources, module):
    """模块叫到的、需要真产物的助手名列表。"""
    _tree, _definitions, imported = sources[module]
    found = set()
    for call in module_calls(module_body(sources, module, None)):
        if call[0] == "attr":
            target, name = imported.get(call[1]), call[2]
        else:
            target, name = imported.get(call[1]), call[1]
        if target in PORTABLE_PRODUCT_MODULES and name in PORTABLE_PRODUCT_CALLS:
            found.add("%s.%s" % (target, name))
    return sorted(found)


def full_tier_class(module):
    reason = str(FULL_TIER_ONLY.get(module) or "").strip()
    if not reason.startswith("[") or "]" not in reason:
        return None
    return reason[1:reason.index("]")]


def full_tier_class_problems():
    problems = []
    for module in sorted(FULL_TIER_ONLY):
        tag = full_tier_class(module)
        if tag not in FULL_TIER_CLASSES:
            problems.append("%s: its FULL_TIER_ONLY reason has to start with one of %s (got %r): the full tier holds"
                            " two kinds of module -- one whose evidence is a portable-build product and one that is"
                            " merely too slow -- and every entry has to say which one it is"
                            % (module, sorted(FULL_TIER_CLASSES), tag))
    return problems


def portable_tier_problems():
    """不变量一：要 portable-build 产物的模块必须在 full 档。反方向不判（full 也收「只是太慢」的模块）。"""
    problems = []
    sources = module_sources()
    needs = {}
    for module in module_names(DEFAULT_PATTERN):
        if module not in sources:
            continue
        helpers = portable_helpers_of(sources, module)
        if helpers:
            needs[module] = helpers
    for module in sorted(needs):
        if module in PORTABLE_ABSENCE_JUDGES:
            continue
        if module not in FULL_TIER_ONLY:
            problems.append("%s: it calls %s, so its evidence is a portable-build product, and it is not in"
                            " FULL_TIER_ONLY (the portable build only exists in the full tier, so a criterion that"
                            " consumes it cannot be in the fast one)" % (module, ", ".join(needs[module])))
        elif full_tier_class(module) != "portable":
            problems.append("%s: it calls %s and its FULL_TIER_ONLY reason is tagged [%s]: a module whose evidence is a"
                            " portable-build product has to be tagged [portable]"
                            % (module, ", ".join(needs[module]), full_tier_class(module)))
    for module in sorted(FULL_TIER_ONLY):
        if full_tier_class(module) == "portable" and module not in needs:
            problems.append("%s: its FULL_TIER_ONLY reason says [portable], but no call in its source needs a"
                            " portable-build product (the tag has to be the fact, not the habit)" % module)
    return problems


def window_budget_problems():
    """不变量四：开真窗口的模块必须在 WINDOW_COLD_START_BUDGETS 里占一条（预算 + 理由）。"""
    problems = []
    sources = module_sources()
    for module in module_names(DEFAULT_PATTERN):
        if module not in sources:
            continue
        starter = window_starter_of(sources, module)
        if starter is None:
            continue
        if module not in WINDOW_COLD_START_BUDGETS:
            problems.append("%s: it starts the window program through %s() and registers no window cold-start budget"
                            " (every module that opens a window has to occupy one row in WINDOW_COLD_START_BUDGETS,"
                            " with the number of cold starts it may spend and the reason for that number)"
                            % (module, starter))
    return problems


def tier_partition_problems():
    """不变量三：fast 是 full 的子集，full 与 self-test 不相交，而且每个模块恰好落在一档里。"""
    problems = []
    fast = set(tier_modules(DEFAULT_PATTERN, TIER_FAST))
    full = set(tier_modules(DEFAULT_PATTERN, TIER_FULL))
    self_tier = set(tier_modules(DEFAULT_PATTERN, TIER_SELF))
    for module in sorted(fast - full):
        problems.append("%s: the fast tier collects it and the full tier does not (fast has to be a subset of full:"
                        " whatever the fast tier runs, a wider run runs too)" % module)
    for module in sorted(full & self_tier):
        problems.append("%s: the full tier and the self-test tier both collect it (they must not intersect: a module"
                        " judges either the product or the repository's non-product half)" % module)
    covered = set()
    for name in TIERS:
        covered |= set(tier_modules(DEFAULT_PATTERN, name))
    for module in sorted(set(module_names(DEFAULT_PATTERN)) - covered):
        problems.append("%s: no tier collects it (every module has to land in one of the three tiers)" % module)
    return problems


def module_names(pattern):
    names = set()
    for segment in pattern_segments(pattern):
        for path in glob.glob(os.path.join(MODULES, segment)):
            if not os.path.isfile(path) or not path.lower().endswith(".py"):
                continue
            name = os.path.splitext(os.path.basename(path))[0]
            if name.startswith("_"):
                continue
            names.add(name)
    return sorted(names)


def tier_modules(pattern, tier):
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
    parts = []
    for name, modules, hint in uncollected_buckets(pattern, tier):
        where = " (modules: %s)" % ", ".join(modules) if with_modules and modules else ""
        cases = sum(counts.get(module) or 0 for module in modules)
        parts.append("%s tier %s%s (run them with: %s)" % (name, case_count(cases), where, hint))
    return "; ".join(parts)


def run_label(args):
    return "pattern" if args.pattern is not None else args.tier


def reports_scope(args):
    return args.pattern is None and args.tier != TIER_SELF


def module_suite(name):
    return unittest.defaultTestLoader.discover(MODULES, pattern=name + ".py", top_level_dir=MODULES)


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
        except Exception:      # noqa: BLE001
            pass
    return str(case)


def is_subtest(case):
    cls = type(case)
    return cls.__name__ == "_SubTest" and getattr(cls, "__module__", "") == "unittest.case"


def subtest_of(case):
    if not is_subtest(case):
        return None
    owner = case_name(case.test_case)
    ident = case_name(case)
    return owner, (ident[len(owner):].strip() if ident.startswith(owner) else ident)


def class_id(case):
    cls = type(case)
    return "%s.%s" % (getattr(cls, "__module__", ""),
                      getattr(cls, "__qualname__", getattr(cls, "__name__", "?")))


def holder_cases(case, cases):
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
    return "1 case" if n == 1 else "%d cases" % n
