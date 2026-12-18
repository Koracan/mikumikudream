#!/usr/bin/env python3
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

MODULES = os.path.join(HERE, "modules")
FULL_MODULES = os.path.join(HERE, "full")
SELF_MODULES = os.path.join(HERE, "self")
MODULE_DIRS = (MODULES, FULL_MODULES, SELF_MODULES)

for _directory in MODULE_DIRS:
    if os.path.isdir(_directory) and _directory not in sys.path:
        sys.path.insert(0, _directory)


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



PACKAGE_CONSUMERS = {
    "test_08_qt_whitelist",
    "test_09_crt_app_local",
    "test_11_portable_package",
    "test_16_packaged_acceptance_extended",
    "test_17_packaged_menu_row",
    "test_37_control_port_notices_in_the_package",
    "test_48_the_artifact_claims_no_test_injection",
    "test_130_the_plugins_reach_the_package",
    "test_190_the_bundled_pip_lifecycle",
}

TIER_FAST = "fast"
TIER_FULL = "full"
TIER_SELF = "self-test"

TIER_DIRS = {
    TIER_FAST: (MODULES,),
    TIER_FULL: (MODULES, FULL_MODULES),
    TIER_SELF: (SELF_MODULES,),
}
TIERS = (TIER_FAST, TIER_FULL, TIER_SELF)

DEFAULT_PATTERN = "test_*.py"


def normalize_pattern(pattern):
    if pattern is None:
        return None
    return pattern if pattern.lower().endswith(".py") else pattern + ".py"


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

RUN_EXIT_OK = 0
RUN_EXIT_PRODUCT_RED = 1
RUN_EXIT_REFUSED = 2
RUN_EXIT_NO_VERDICT = 3


PACK_COMMAND_ENV = "MMDM_TEST_PACK"
PACKAGE_ARCHIVE_ENV = "MMDM_TEST_PACKAGE_ARCHIVE"
PACKAGE_ROOT_ENV = "MMDM_TEST_PACKAGE_ROOT"

RUN_LOCK_PATH = os.path.join(tmp_root.TEST_TMP, "run-all.lock")
RUN_LOCK_ENV = "MMDM_TEST_RUN_LOCK"

RESULTS_DIRNAME = os.path.join("build", "test-results")
STAGE_MARK = "[STAGE]"

SCENE_DIRNAME = "run-all"

SCENE_NAME_UNSAFE = re.compile(r"[^0-9A-Za-z_.-]")


def scene_token(text):
    return SCENE_NAME_UNSAFE.sub("_", str(text or "")) or "_"


def scene_dir():
    return tmp_root.tmp_dir(SCENE_DIRNAME)


def transcript_of(scene_path):
    return os.path.splitext(scene_path)[0] + ".transcript.txt"


def module_scene_paths(slot, module, token):
    scene = os.path.join(scene_dir(), "%03d-%s-%s.json"
                         % (slot, scene_token(module), scene_token(token)))
    return scene, transcript_of(scene)


OUTPUT_TAIL_LINES = 20
OUTPUT_TAIL_CHARS = 1200
DEAD_TRANSCRIPT_LINES = 60
DEAD_TRANSCRIPT_CHARS = 8000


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


def cpu_count():
    return os.cpu_count() or 1


def default_jobs():
    return max(1, min(cpu_count(), DEFAULT_JOBS_CAP))


def module_names(pattern, dirs=MODULE_DIRS):
    names = set()
    for directory in dirs:
        for path in glob.glob(os.path.join(directory, pattern)):
            if not os.path.isfile(path) or not path.lower().endswith(".py"):
                continue
            name = os.path.splitext(os.path.basename(path))[0]
            if name.startswith("_"):
                continue
            names.add(name)
    return sorted(names)


def tier_modules(pattern, tier):
    return module_names(pattern, TIER_DIRS[tier])


def module_file(name):
    for directory in MODULE_DIRS:
        path = os.path.join(directory, name + ".py")
        if os.path.isfile(path):
            return path
    return None


def run_label(args):
    return "pattern" if args.pattern is not None else args.tier


def module_suite(name):
    path = module_file(name)
    directory = os.path.dirname(path) if path else MODULES
    return unittest.defaultTestLoader.discover(directory, pattern=name + ".py", top_level_dir=directory)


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
