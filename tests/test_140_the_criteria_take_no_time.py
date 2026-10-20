#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/*.py -- the criteria take no time and bound no duration-shaped reading
import ast
import os
import re
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all_collect  # noqa: E402
import tmp_root  # noqa: E402

SURFACE_DIR = "tests"
# 扫面至少要有这么多模块，这条判据才不是空转（真树今天 221）
SURFACE_FLOOR = 200
WINDOW = 8
# 那一句自检标记就是 runner 认的那一句：本模块自己带一份，别处不许再抄第二份
SELF_TEST_MARK = "SELF-TEST-MODULE:"


CLOCK_ATTRS = {
    "time": ("time", "time_ns", "monotonic", "monotonic_ns", "perf_counter", "perf_counter_ns",
             "process_time", "process_time_ns", "thread_time", "thread_time_ns", "clock",
             "clock_gettime", "clock_gettime_ns", "gmtime", "localtime", "ctime", "asctime",
             "strftime", "mktime", "sleep"),
    "datetime": ("now", "utcnow", "today", "datetime.now", "datetime.utcnow", "datetime.today",
                 "date.today"),
    "os": ("times",),
    "timeit": ("timeit", "repeat", "default_timer"),
}
MODULE_LIKE = {"datetime": ("datetime", "date"), "time": ()}

TIMEOUT_PARAMETERS = ("timeout", "read_timeout", "write_timeout", "connect_timeout", "send_timeout",
                      "recv_timeout", "wait_timeout", "join_timeout", "idle_timeout", "stall_timeout")
TIMEOUT_METHODS = ("settimeout", "setdefaulttimeout")

DURATION_HEADS = ("elapsed", "duration", "waited", "lag", "latency", "delay", "spent")
DURATION_TAILS = ("ms", "msec", "millis", "micros", "nanos", "ns", "us", "sec", "secs", "second",
                  "seconds", "duration", "elapsed", "waited", "lag", "latency", "delay", "spent",
                  "time")
AMBIGUOUS_NAMES = ("time",)
UPPER_BOUND_ASSERTS = ("assertLess", "assertLessEqual")
NEGATED = {ast.Lt: ast.GtE, ast.LtE: ast.Gt, ast.Gt: ast.LtE, ast.GtE: ast.Lt}

RULES = ("CLOCK", "TIMEOUT", "CEILING", "PARSE")


def words(name):
    for part in re.split(r"[^0-9A-Za-z]+|(?<=[a-z0-9])(?=[A-Z])", name):
        if part:
            yield part.lower()


def is_duration_name(name):
    parts = list(words(name))
    if not parts:
        return False
    if len(parts) == 1 and parts[0] in AMBIGUOUS_NAMES:
        return False
    return parts[0] in DURATION_HEADS or parts[-1] in DURATION_TAILS


def duration_name(node):
    for item in ast.walk(node):
        name = None
        if isinstance(item, ast.Name):
            name = item.id
        elif isinstance(item, ast.Attribute):
            name = item.attr
        elif isinstance(item, ast.Constant) and isinstance(item.value, str):
            name = item.value
        elif isinstance(item, ast.keyword) and item.arg:
            name = item.arg
        if name and is_duration_name(name):
            return name
    return None


def number_of(node, declared):
    if isinstance(node, ast.Constant):
        return isinstance(node.value, (int, float)) and not isinstance(node.value, bool)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        return number_of(node.operand, declared)
    if isinstance(node, ast.BinOp):
        return number_of(node.left, declared) and number_of(node.right, declared)
    return isinstance(node, ast.Name) and node.id in declared


def declared_numbers(tree):
    """the numbers this module declares at module level: a budget, not a reading"""
    names = set()
    for _pass in range(len(tree.body) + 1):
        grown = False
        for node in tree.body:
            targets, value = (), None
            if isinstance(node, ast.Assign):
                targets, value = node.targets, node.value
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets, value = (node.target,), node.value
            for target in targets:
                if isinstance(target, ast.Name) and target.id not in names:
                    if number_of(value, names):
                        names.add(target.id)
                        grown = True
        if not grown:
            break
    return names


def two_readings(left, right, declared):
    """both sides are duration-shaped readings of this run, neither a declared number"""
    if number_of(left, declared) or number_of(right, declared):
        return False
    return duration_name(left) is not None and duration_name(right) is not None


def a_ceiling(left, right, declared):
    if two_readings(left, right, declared):
        return None
    for side in (left, right):
        shaped = None if isinstance(side, ast.Constant) else duration_name(side)
        if shaped:
            return shaped
    return None


def a_bound_below(left, right, declared):
    if two_readings(left, right, declared):
        return None
    return None if isinstance(left, ast.Constant) else duration_name(left)


def attribute_chain(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return list(reversed(parts))
    return None


def imports_of(tree):
    modules, names = {}, {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules[alias.asname or alias.name.split(".")[0]] = alias.name
        elif isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                names[alias.asname or alias.name] = (node.module, alias.name)
    return modules, names


def resolve_call(func, modules, names):
    chain = attribute_chain(func)
    if not chain:
        return (None, None)
    head, rest = chain[0], chain[1:]
    if head in modules:
        return (modules[head], ".".join(rest))
    if head in names:
        module, name = names[head]
        if not rest:
            return (module, name)
        if name in MODULE_LIKE.get(module, ()):
            return (module, ".".join([name] + rest))
        return (module, name)
    return (head, ".".join(rest))


def is_none(node):
    return isinstance(node, ast.Constant) and node.value is None


def clock_why(node, modules, names):
    module, attribute = resolve_call(node.func, modules, names)
    banned = CLOCK_ATTRS.get(module)
    if not banned or attribute not in banned:
        return None
    chain = ".".join(attribute_chain(node.func) or [attribute])
    if attribute.split(".")[-1] == "sleep":
        return "sleeps: %s()" % chain
    return "reads the machine's clock: %s()" % chain


def timeout_why(node):
    for keyword in node.keywords:
        if keyword.arg in TIMEOUT_PARAMETERS and not is_none(keyword.value):
            return "hands a duration to %s=" % keyword.arg
    chain = attribute_chain(node.func)
    if chain and chain[-1] in TIMEOUT_METHODS and node.args and not is_none(node.args[0]):
        return "hands a duration to %s()" % chain[-1]
    return None


def assert_operands(node):
    if len(node.args) >= 2:
        return [node.args[0], node.args[1]]
    named = [keyword.value for keyword in node.keywords if keyword.arg in ("first", "second")]
    return named if len(named) == 2 else None


def ceiling_why(node, declared):
    chain = attribute_chain(node.func)
    name = chain[-1] if chain else None
    if name in UPPER_BOUND_ASSERTS:
        operands = assert_operands(node)
        if not operands:
            return None
        shaped = a_ceiling(operands[0], operands[1], declared)
        if shaped:
            return "%s puts an upper bound on the duration-shaped reading %r" % (name, shaped)
        return None
    if name is None or not name.startswith("assert") or not node.args:
        return None
    flip = name == "assertFalse"
    tested = node.args[0]
    if isinstance(tested, ast.UnaryOp) and isinstance(tested.op, ast.Not):
        flip = not flip
        tested = tested.operand
    for item in ast.walk(tested):
        if not isinstance(item, ast.Compare) or len(item.ops) != 1:
            continue
        operator = type(item.ops[0])
        if flip:
            if operator not in NEGATED:
                continue
            operator = type(NEGATED[operator]())
        if operator in (ast.Lt, ast.LtE):
            shaped = a_ceiling(item.left, item.comparators[0], declared)
            if shaped:
                return ("%s puts an upper bound on the duration-shaped reading %r (the requirement"
                        " is the negation)" % (name, shaped))
        elif operator in (ast.Gt, ast.GtE):
            shaped = a_bound_below(item.left, item.comparators[0], declared)
            if shaped:
                return ("%s demands the duration-shaped reading %r come in *over* a bound" % (name,
                                                                                            shaped))
    return None


def verdict_bodies(tree):
    found = set()

    def visit(node):
        verdict = False
        for child in ast.iter_child_nodes(node):
            if visit(child):
                verdict = True
        if isinstance(node, ast.Raise):
            verdict = True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr in ("append", "extend"):
            verdict = True
        if isinstance(node, ast.If) and verdict:
            found.add(id(node))
        return verdict

    visit(tree)
    return found


def failure_ceiling_why(node, declared):
    tested = node.test
    flip = False
    if isinstance(tested, ast.UnaryOp) and isinstance(tested.op, ast.Not):
        tested, flip = tested.operand, True
    if not isinstance(tested, ast.Compare) or len(tested.ops) != 1:
        return None
    operator = type(tested.ops[0])
    if flip:
        if operator not in NEGATED:
            return None
        operator = type(NEGATED[operator]())
    if operator not in (ast.Gt, ast.GtE):
        return None
    shaped = a_bound_below(tested.left, tested.comparators[0], declared)
    if shaped:
        return ("the failure condition bounds the duration-shaped reading %r above" % shaped)
    return None


def module_findings(rel, text):
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        return [("PARSE", exc.lineno or 1, "", "cannot be parsed: %s" % exc)]
    modules, names = imports_of(tree)
    verdict = verdict_bodies(tree)
    declared = declared_numbers(tree)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            why, rule = clock_why(node, modules, names), "CLOCK"
            if why is None:
                why, rule = timeout_why(node), "TIMEOUT"
            if why is None:
                why, rule = ceiling_why(node, declared), "CEILING"
            if why is not None:
                found.append((rule, node.lineno, "", why))
        elif isinstance(node, ast.If) and id(node) in verdict:
            why = failure_ceiling_why(node, declared)
            if why is not None:
                found.append(("CEILING", node.test.lineno, "", why))
    return sorted(found, key=lambda item: (item[1], item[0]))



MACHINE_HALF = {
    "run_all.py": "整跑自己那一半：它量的正是「这一块/这一例花了多久」（started = time.time() … elapsed），"
                  "读数进结果文件与 [PERF] 那种「a hint, not a verdict」的通道。",
    "run_all_collect.py": "停滞检测（票 01 唯一那道界）自己的钟：self._started 与 case_times —— 它判的是"
                          "「整跑有没有在推进」，不是「这一块花了多久」。",
    "run_all_graph.py": "陈旧二进制守卫那一半：给 ninja -t deps 那次子调用一个界，并把时刻格式化成报告里"
                        "的一行（fmt_time）；问不到图就走具名拒绝，读数不进判决。",
    "run_all_lock.py": "整跑锁自己：锁的属主写成「pid-毫秒」，读到别人刚建出来、内容还没写进去的锁文件时"
                       "等一下再读 —— 守卫的实现，不是判据。",
    "run_all_report.py": "结果文件自己的 UTC 戳（utc_stamp()）与 PERF 那一行的生产者（一条块的 elapsed 过"
                         "了目标只记一行；test_run_all_perf 钉住它不许接到判决上）。",
    "test_run_all_bench_machine_face.py": "判 bench 那台机器那一面：它真的把 bench 入口与 runner 跑起来"
                                          "（子进程得有界），判的是退出码与两份产物。",
    "test_run_all_lock.py": "判整跑锁：持锁那份是假模块，真正的整跑在这里被启动（子进程有界），还要伪造一份"
                            "陈旧的锁文件。",
    "test_run_all_skip_path.py": "判「缺资产的用例记 skip」那条路：它真的在假仓库里跑一次整跑（子进程有界）。",
    "test_run_all_result_file.py": "判整跑写下的**读数文件**（每例那格 elapsed 的形状与量级）：它断言的是那个"
                                   "**记录下来的**读数（不是负数、不是零）—— 机器那半的读数属于测量，而"
                                   "\"读数不许接到判决上\"由 test_run_all_perf 钉住。这一条是名字约定生效之后才露出来的"
                                   "（写成 `assertTrue(… >= 0.0)` 的地板），它按自己的标记就归机器那半。",
    "test_run_all_stale_guard.py": "判陈旧二进制守卫：它真的在假仓库里跑整跑（子进程有界）。",
    "test_run_all_tiers.py": "判档的登记表与射程：它真的用 --list 与几个 pattern 跑整跑（子进程有界）。",
}

PAYLOAD_TREES = {
    "blender": "载荷脚本：这一段是**给 blender 跑的**（abc_check.py / empty_session_probe.py 由那台机器"
               "执行），判据只读它写下的产物。",
    "fake_mmdbridge_for_tests": "假 mmdbridge：它模拟的是**产品那一侧**的导出桥（被产品当脚本跑，也被"
                                " test_27_collect_semantics 当替身导入），里面写的是产品自己的调用形状。",
    "fake_ninja_for_tests": "假 ninja：测试机器拿它冒充 ninja（run_all_harness 把 -t deps 那次调用指到"
                            "它），它与判据之间隔着一次子进程。",
}

EXEMPT_SITES = {
    ("tests/test_122_the_beat_clock_keeps_its_schedule.py", "CLOCK", "sent = time.perf_counter()"):
        (1, "判据自己的**采样时刻**（票 06 Class 5 第 1 条）：产品今天没有绝对时间线可读，判决读的是它"
            "自报的 beat_count / schedule_lag_ms，采样刻度 = 收到的墙钟 - 产品自报的 duration_ms。机器越"
            "忙 ⇒ 采样间隔越长 ⇒ 算出的拍/秒更小（只可能漏一次连发、不可能造一个）。要退休它需产品侧报出"
            "一条时间线（另一票）。"),
    ("tests/test_122_the_beat_clock_keeps_its_schedule.py", "CLOCK", "received = time.perf_counter()"):
        (1, "同上一处：这一对 perf_counter 是同一条采样刻度（发出与收到两个时刻相减），理由逐字同上。"),
    ("tests/test_78_physics_fences.py", "CEILING",
     'self.assertLess(abs(report["run"]["step_seconds"] - expected) / expected, 1e-8,'):
        (1, "仿真时间，不是墙钟（票 06 Class 5 第 5 条 / census 的「不是墙钟、长得像墙钟」那一节）："
            "step_seconds 是物理子步的**仿真**步长，这条断言比的是它算出来的相对误差（1e-8 的浮点尺子）。"),
    ("tests/test_78_physics_fences.py", "CEILING",
     'self.assertLess(abs(report["run"]["step_seconds"] * 60.0 * 2.0 - 1.0), 1e-8, report["run"])'):
        (1, "同上：仿真的 step_seconds 折算回帧率之后必须等于 1（浮点相对误差 1e-8），与墙钟无关。"),
    ("tests/test_78_physics_fences.py", "CEILING",
     'self.assertLess(abs(report2["run"]["step_seconds"] * 30.0 * 2.0 - 1.0), 1e-8, report2["run"])'):
        (1, "同上（反证臂那一份读数）：仿真的 step_seconds 折算回帧率之后必须等于 1，与墙钟无关。"),
    ("tests/test_114_the_world_keeps_running.py", "CEILING", "if span_ms * 2 > HIDDEN_MS:"):
        (1, "**器械自己的前提**（票 08，定义 vs 定义）：左边 span_ms 是这一族自己算出来的跨度（格数 × 产品"
            "自报的一格多久），右边 HIDDEN_MS 是那条注入窗口的长度 —— 两边都是这一族自己的常数、没有读数进"
            "判决。它判的是「那一段读数会不会落在窗口外面」这条**器械前提**，与机器忙闲无关。"),
    ("tests/test_122_the_beat_clock_keeps_its_schedule.py", "CEILING",
     'elif reading["schedule_lag_max_ms"] > ONE_GRID_MS:'):
        (1, "钟自己的**日程承诺**、定义型（票 06 Class 5 第 2 条的 ONE_GRID_MS 家族）：读的是产品自报的"
            " schedule_lag_max_ms，比的是\"落后至多一格\"这条定义（超一格它按定义就该重锚到 now）。"
            "负载相关的那条带宽上限已随票 10 搬去 benchmarks/beat_clock_hold_band.py。"),
    ("tests/test_114_the_world_keeps_running.py", "CEILING", "elif lag > ONE_GRID_MS:"):
        (1, "与上一处同一条读数、同一个定义（这里那一格叫 lag，取自 clock_cell(read, \"schedule_lag_ms\")，"
            "单位是毫秒）：判的是产品自报的日程落后有没有越过\"一格\"这条**定义**，不是判据自己掐的秒数。"
            "票 06 Class 5 第 2 条的 ONE_GRID_MS 家族；要退休它需产品侧把这条承诺换成可判的事件（另一票）。"),
}

TEXT_TRAPS = (
    ("tests/test_122_the_beat_clock_keeps_its_schedule.py", "time.sleep(%.3f)"),
    ("tests/test_98_mcp_can_act.py", "__import__('time').sleep(%r)"),
    ("tests/test_101_the_queued_request_gets_its_answer.py", "t = time.time()"),
)


def surface_files(root):
    tests = os.path.join(root, SURFACE_DIR)
    names = []
    for name in sorted(os.listdir(tests)):
        if name in MACHINE_HALF or not name.endswith(".py"):
            continue
        if os.path.isfile(os.path.join(tests, name)):
            names.append(name)
    return ["%s/%s" % (SURFACE_DIR, name) for name in names]


def read_module(root, rel):
    with open(os.path.join(root, rel.replace("/", os.sep)), "r", encoding="utf-8",
              errors="replace") as handle:
        return handle.read()


def scan(root):
    findings, scanned = [], []
    for rel in surface_files(root):
        scanned.append(rel)
        text = read_module(root, rel)
        lines = text.splitlines()
        for rule, line, _text, why in module_findings(rel, text):
            source = lines[line - 1].strip() if 0 < line <= len(lines) else ""
            findings.append((rule, rel, line, source, why))
    return findings, scanned


def scan_of_one(rel, text):
    lines = text.splitlines()
    found = []
    for rule, line, _text, why in module_findings(rel, text):
        source = lines[line - 1].strip() if 0 < line <= len(lines) else ""
        found.append((rule, rel, line, source, why))
    return found


def tree_names(root):
    tests = os.path.join(root, SURFACE_DIR)
    return sorted(name for name in os.listdir(tests)
                  if os.path.isdir(os.path.join(tests, name)) and name != "__pycache__")


def self_test_marker(text):
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#") and SELF_TEST_MARK in stripped:
            return stripped
    return None


def registry_problems(root, findings, machine_half=None, trees=None, exemptions=None):
    machine_half = MACHINE_HALF if machine_half is None else machine_half
    trees = PAYLOAD_TREES if trees is None else trees
    exemptions = EXEMPT_SITES if exemptions is None else exemptions
    problems = []
    measured = {}
    for rule, rel, _line, source, _why in findings:
        measured[(rel, rule, source)] = measured.get((rel, rule, source), 0) + 1
    for key in sorted(exemptions):
        rel, rule, source = key
        count, reason = exemptions[key]
        if rule not in RULES:
            problems.append("%s: %r is not one of this criterion's rules (%s): %s"
                            % (rel, source, rule, ", ".join(RULES)))
        if not str(reason or "").strip():
            problems.append("%s: the reason is empty (every exemption has to say why it is not a load"
                            " assertion)" % rel)
        if not os.path.isfile(os.path.join(root, rel.replace("/", os.sep))):
            problems.append("%s: this exemption points at a file that is not in the tree" % rel)
            continue
        found = measured.get(key, 0)
        if found != count:
            problems.append("%s: this exemption registers count=%d for [%s] %r, measured %d (a site that"
                            " moved away is a stale exemption; a second one in the same file is a new"
                            " violation)" % (rel, count, rule, source, found))
    for name in sorted(machine_half):
        path = os.path.join(root, SURFACE_DIR, name)
        if not os.path.isfile(path):
            problems.append("tests/%s: this module of the machine half is not in the tree" % name)
            continue
        if not str(machine_half[name] or "").strip():
            problems.append("tests/%s: the reason is empty (every carve-out has to say why its readings"
                            " never become a verdict)" % name)
        rel = "%s/%s" % (SURFACE_DIR, name)
        text = read_module(root, rel)
        if not module_findings(rel, text):
            problems.append("tests/%s: nothing in it takes time any more, so this carve-out covers"
                            " nothing (a carve-out that covers nothing is a blanket tolerance: delete it,"
                            " deliberately)" % name)
        if name.startswith("test_"):
            module = name[:-3]
            if module not in run_all_collect.SELF_TEST_ONLY:
                problems.append("tests/%s: the machine half is part of the test machine, so it has to be"
                                " one of the self-test tier's modules (SELF_TEST_ONLY does not name it)"
                                % name)
            if self_test_marker(text) is None:
                problems.append("tests/%s: its source carries no %s marker (the marker is what makes it"
                                " self-declare)" % (name, SELF_TEST_MARK))
    for name in sorted(trees):
        path = os.path.join(root, SURFACE_DIR, name)
        if not os.path.isdir(path):
            problems.append("tests/%s/: this payload tree is not in the tree" % name)
            continue
        if not str(trees[name] or "").strip():
            problems.append("tests/%s/: the reason is empty (every tree outside the surface has to say"
                            " what it is)" % name)
        inner = sorted(os.listdir(path))
        if not any(entry.endswith(".py") for entry in inner):
            problems.append("tests/%s/: this tree holds no .py at all (a payload tree that is gone is a"
                            " stale boundary)" % name)
        for entry in inner:
            if entry.startswith("test_") and entry.endswith(".py"):
                problems.append("tests/%s/%s: a criterion living outside tests/*.py would never be"
                                " collected and would never be scanned (the runner's glob is flat)"
                                % (name, entry))
    for name in tree_names(root):
        if name not in trees:
            problems.append("tests/%s/: nobody declares this tree (payload, fixture or criterion? a tree"
                            " nobody declares is a surface nobody declares)" % name)
    return problems


def judge(root):
    findings, scanned = scan(root)
    used, violations = {}, []
    for rule, rel, line, source, why in findings:
        key = (rel, rule, source)
        if key in EXEMPT_SITES:
            used[key] = used.get(key, 0) + 1
            continue
        violations.append((rule, rel, line, why))
    return violations, used, registry_problems(root, findings), scanned


def verdict(rule, rel, line, why):
    return "[%s] %s:%d: %s" % (rule, rel, line, why)


def bounded(items, window=WINDOW, pointer=None):
    lines = ["%d item(s):" % len(items)]
    lines.extend(items[:window])
    if len(items) > window:
        lines.append("... and %d more%s" % (len(items) - window,
                                           "" if pointer is None else " (%s)" % pointer))
    return "\n".join(lines)


class TheCriteriaHalfTest(unittest.TestCase):

    COUNT_SHAPED = (
        ("tests/test_114_the_world_keeps_running.py", "if abs(walked - phase_beats) > allowance:"),
        ("tests/test_114_the_world_keeps_running.py", "if beats > expected * 2.5 + 5:"),
        ("tests/test_114_the_world_keeps_running.py", "if beats >= elapsed * 0.6:"),
        ("tests/control_port_support.py",
         'enough = seen["held"] and seen["running_ms"] >= int(want_running_ms)'),
    )

    RATIO_SHAPED = (
        ("tests/test_68_export_progress.py", "test.assertLessEqual(first_ms * 2, op_ms,"),
    )

    @classmethod
    def setUpClass(cls):
        # 真树只扫一遍（两百多个模块，一次约四秒）：两条腿判的是同一份读数
        cls.violations, cls.used, cls.problems, cls.scanned = judge(ROOT)

    def test_the_criteria_half_of_this_tree_takes_no_time(self):
        violations, used, problems, scanned = self.violations, self.used, self.problems, self.scanned
        print("[T140] the rule: a criterion's verdict must not depend on how busy this machine is")
        print("[T140] the surface: %s/*.py minus the machine half -> %d module(s) under %s"
              % (SURFACE_DIR, len(scanned), ROOT))
        print("[T140] the rules: [CLOCK] a clock or a sleep / [TIMEOUT] a duration handed to a timeout"
              " parameter / [CEILING] an upper bound on a duration-shaped reading (assertLess* / a"
              " < comparison in an assertion / a > or >= failure condition whose left side is a"
              " duration-shaped reading) -- against a number this module declares, never against another"
              " duration-shaped reading: two readings of one run are a ratio, and load lifts both sides"
              " together")
        print("[T140] the name convention: a name is a duration reading when its first word is one of"
              " %s, or its last word is one of %s -- and the reading is the LEFT side of a comparison"
              " (names that do not say what they are are not judged)"
              % (", ".join(DURATION_HEADS), ", ".join(DURATION_TAILS)))
        print("[T140] the machine half (%d module(s), carved out by name; the readings there never become"
              " a verdict):" % len(MACHINE_HALF))
        for name in sorted(MACHINE_HALF):
            rel = "%s/%s" % (SURFACE_DIR, name)
            print("[T140]   %s -- %d site(s) today -- %s"
                  % (rel, len(module_findings(rel, read_module(ROOT, rel))),
                     " ".join(MACHINE_HALF[name].split())))
        print("[T140] the payload trees (not criteria: the runner collects tests/*.py only):")
        for name in sorted(PAYLOAD_TREES):
            print("[T140]   %s/%s/ -- %s" % (SURFACE_DIR, name, " ".join(PAYLOAD_TREES[name].split())))
        print("[T140] the exemptions (%d site(s), each with its own reason):" % len(EXEMPT_SITES))
        for (rel, rule, source), (count, _reason) in sorted(EXEMPT_SITES.items()):
            print("[T140]   [%s] %s (count=%d) -- %s" % (rule, rel, count, source))
        print("[T140] the named limits of the scan: a name that does not say what it is, a reading"
              " written on the right side, a bound hoisted into a boolean before it reaches a verdict,"
              " and a floor written as a comparison instead of assertGreater* -- all written down in"
              " the module docstring")
        print("[T140] the verdict: %d violation(s), %d module(s) scanned, %d registry problem(s)"
              % (len(violations), len(scanned), len(problems)))
        for key in sorted(used):
            print("[T140] exemption used: [%s] %s -- %s" % (key[1], key[0], key[2]))
        self.assertEqual([], [verdict(*item) for item in violations],
                         "a criterion in this tree takes time or bounds a duration-shaped reading:\n%s"
                         % bounded([verdict(*item) for item in violations],
                                   pointer="mise run test --tier self-test"))
        self.assertEqual([], problems, "the three registries do not reconcile:\n%s"
                         % bounded(problems, pointer="tests/test_140_the_criteria_take_no_time.py"))
        self.assertEqual(sorted(EXEMPT_SITES), sorted(used),
                         "the exempt sites are not all live on this tree (the registry says count>=1): %s"
                         % sorted(used))
        self.assertTrue(scanned, "the surface came back empty")

    def test_the_surface_is_the_modules_the_runner_collects_and_their_helpers(self):
        scanned = self.scanned
        self.assertTrue(len(scanned) >= SURFACE_FLOOR,
                        "the scan surface shrank to %d module(s): this criterion would spin on nothing"
                        % len(scanned))
        for rel in scanned:
            self.assertEqual(SURFACE_DIR, os.path.dirname(rel),
                             "%s is not one of the modules the runner collects (its glob is flat)" % rel)
        for name in sorted(MACHINE_HALF):
            self.assertNotIn("%s/%s" % (SURFACE_DIR, name), scanned,
                             "%s is registered as the machine half yet it was scanned" % name)
            self.assertTrue(os.path.isfile(os.path.join(ROOT, SURFACE_DIR, name)),
                            "%s is registered and it is not in the tree" % name)
        for rel, needle in TEXT_TRAPS:
            self.assertIn(rel, scanned, "%s is a premise of this arm and it is not on the surface" % rel)
            text = read_module(ROOT, rel)
            self.assertIn(needle, text,
                          "%s no longer carries the known text trap %r: if it moved, this premise has to"
                          " move with it" % (rel, needle))
            found = [(rule, line) for rule, _file, line, source, _why in scan_of_one(rel, text)
                     if (rel, rule, source) not in EXEMPT_SITES]
            self.assertEqual([], found,
                             "%s is judged by its calls only and it came back with a violation (the"
                             " traps there are strings): %s" % (rel, found))

    def test_the_count_shaped_comparisons_are_not_reported(self):
        for rel, needle in self.COUNT_SHAPED:
            self.assertIn(rel, self.scanned, "%s is a premise of this arm and it is not on the surface"
                          % rel)
            stripped = [line.strip() for line in read_module(ROOT, rel).splitlines()]
            self.assertIn(needle, stripped,
                          "%s no longer carries %r: this premise has to move with it" % (rel, needle))
            number = stripped.index(needle) + 1
            found = [line for _rule, _file, line, _source, _why
                     in scan_of_one(rel, read_module(ROOT, rel))]
            self.assertNotIn(number, found,
                             "%s:%d is not a duration reading (or is a floor) and it was reported"
                             % (rel, number))


    def test_a_ratio_between_two_readings_is_not_reported(self):
        for rel, needle in self.RATIO_SHAPED:
            self.assertIn(rel, self.scanned, "%s is a premise of this arm and it is not on the surface"
                          % rel)
            text = read_module(ROOT, rel)
            stripped = [line.strip() for line in text.splitlines()]
            self.assertIn(needle, stripped,
                          "%s no longer carries %r: this premise has to move with it" % (rel, needle))
            number = stripped.index(needle) + 1
            found = [line for _rule, _file, line, _source, _why in scan_of_one(rel, text)]
            self.assertNotIn(number, found,
                             "%s:%d compares two duration-shaped readings of one run, and a ratio is not"
                             " an upper bound: %s" % (rel, number, found))


class DoctoredCopyTest(unittest.TestCase):

    VICTIMS = ("tests/test_122_the_beat_clock_keeps_its_schedule.py",
               "tests/test_78_physics_fences.py",
               "tests/test_114_the_world_keeps_running.py")

    DOCTORED_NAME = "tests/test_999_a_criterion_that_takes_time.py"
    DOCTORED = [
        "# never collected: this file only ever exists in the copy",
        "import time",
        "",
        "",
        "def read_the_clock():",
        "    return time.monotonic()",
        "",
        "",
        "def sleep_a_bit():",
        "    time.sleep(0.5)",
        "",
        "",
        "def wait_for_it(handle):",
        "    return handle.wait(timeout=30)",
        "",
        "",
        "def close_it(sock):",
        "    sock.settimeout(2.0)",
        "",
        "",
        "def bound_it(case, waited_ms):",
        "    case.assertLess(waited_ms, 50.0)",
        "",
        "",
        "def bound_it_again(case, elapsed):",
        "    case.assertLessEqual(elapsed, 2.0, 'too slow')",
        "",
        "",
        "def bound_it_hard(case, duration_ms):",
        "    case.assertTrue(duration_ms < 900, 'too slow')",
        "",
        "",
        "def bound_it_in_a_problem_list(waited_ms, measured_ms, problems):",
        "    if waited_ms > 50.0:",
        "        problems.append('too slow')",
        "    if measured_ms >= 900:",
        "        problems.append('way too slow')",
        "",
        "",
        "TIME_BUDGET_MS = 3000",
        "",
        "",
        "def bounded_by_a_declared_budget(case, op_ms):",
        "    case.assertLessEqual(op_ms, TIME_BUDGET_MS)",
        "",
        "",
        "def two_readings_of_one_run(case, first_ms, op_ms, problems):",
        "    case.assertLessEqual(first_ms * 2, op_ms)",
        "    case.assertLess(first_ms, op_ms)",
        "    if first_ms * 2 > op_ms:",
        "        problems.append('the progress was dumped at the end')",
    ]
    FLOOR_NAME = "tests/test_997_only_floors.py"
    FLOOR = [
        "def floors(case, waited_ms, problems, read_it_again, beats, expected, elapsed):",
        "    case.assertGreaterEqual(waited_ms, 1500)",
        "    case.assertGreater(waited_ms, 120000, 'it really queued behind')",
        "    while waited_ms < 1500:",
        "        waited_ms = read_it_again()",
        "    if waited_ms < 1500:",
        "        problems.append('it never really ran')",
        "    enough = waited_ms >= 1500",
        "    if enough and beats >= elapsed * 0.6:",
        "        problems.append('the count caught up with the stopped stretch')",
        "    if beats > expected * 2.5 + 5:",
        "        problems.append('too many beats for the frames that ran')",
        "    #   具名边界：先把比较算成一个布尔量、再拿它去攒判词 —— 这一条判据看不见它（docstring 写明了）",
        "    hoisted = measured_ms >= 900",
        "    if hoisted:",
        "        problems.append('invisible to the scan, and said out loud')",
        "    return problems",
    ]
    TRAPS_NAME = "tests/test_998_the_two_known_traps.py"
    TRAPS = [
        "# both known traps live here as text, not as calls",
        "FAKE_NINJA = chr(10).join([",
        "    'def run(self, command):',",
        "    '    return subprocess.run(command, capture_output=True,'",
        "    '                        errors=\"replace\", timeout=self.timeout)',",
        "])",
        "",
        "SPIN_SCRIPT = 'import time' + chr(10) + 'time.sleep(%r)' % 2.0",
        "",
        "",
        "def judge(payload):",
        "    return 'timeout=' in payload and 'time.sleep' in payload",
    ]
    BROKEN_NAME = "tests/test_996_a_module_that_cannot_be_parsed.py"
    BROKEN = ["def broken(:", "    pass"]

    @classmethod
    def setUpClass(cls):
        cls.copy = tmp_root.tmp_dir("t140-clock")
        shutil.rmtree(cls.copy, ignore_errors=True)
        os.makedirs(os.path.join(cls.copy, SURFACE_DIR))
        for name in sorted(MACHINE_HALF):
            cls.copy_in("tests/" + name)
        for rel in cls.VICTIMS:
            cls.copy_in(rel)
        for name in sorted(PAYLOAD_TREES):
            entries = sorted(entry for entry in os.listdir(os.path.join(ROOT, SURFACE_DIR, name))
                             if entry.endswith(".py"))
            cls.copy_in("%s/%s/%s" % (SURFACE_DIR, name, entries[0]))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.copy, ignore_errors=True)

    @classmethod
    def path(cls, rel):
        return os.path.join(cls.copy, rel.replace("/", os.sep))

    @classmethod
    def copy_in(cls, rel):
        dst = cls.path(rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, rel.replace("/", os.sep)), dst)
        return dst

    @classmethod
    def text_of(cls, rel):
        with open(cls.path(rel), "r", encoding="utf-8", newline="") as handle:
            return handle.read()

    def _write(self, rel, text):
        dst = self.path(rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)

    def _inject(self, rel, lines):
        self._write(rel, "\n".join(lines) + "\n")
        self.addCleanup(self._drop, rel)

    def _drop(self, rel):
        try:
            os.remove(self.path(rel))
        except OSError:
            pass

    def _patch(self, rel, text):
        self.addCleanup(self._write, rel, self.text_of(rel))
        self._write(rel, text)

    def _judge(self):
        return judge(self.copy)

    def _violations(self):
        violations, _used, problems, _scanned = self._judge()
        return [verdict(*item) for item in violations], problems


    def test_the_copy_starts_clean_and_carries_the_exempt_sites_verbatim(self):
        violations, used, problems, scanned = self._judge()
        self.assertEqual([], [verdict(*item) for item in violations],
                         "a clean copy is not clean (premise violated):\n%s"
                         % bounded([verdict(*item) for item in violations]))
        self.assertEqual([], problems, "the copy's registries do not reconcile:\n%s" % bounded(problems))
        self.assertEqual(sorted(EXEMPT_SITES), sorted(used),
                         "not every exempt site is live in the copy (the arms below would judge"
                         " nothing): %s" % sorted(used))
        self.assertEqual(len(self.VICTIMS), len(scanned),
                         "the copy's surface is what this criterion installed minus the machine half"
                         " (%d of them): %s" % (len(MACHINE_HALF), scanned))


    def test_a_criterion_that_takes_time_is_red_and_names_every_site(self):
        self._inject(self.DOCTORED_NAME, self.DOCTORED)
        numbers = dict((line, number) for number, line in enumerate(self.DOCTORED, 1))
        expected = [
            "[CLOCK] %s:%d" % (self.DOCTORED_NAME, numbers["    return time.monotonic()"]),
            "[CLOCK] %s:%d" % (self.DOCTORED_NAME, numbers["    time.sleep(0.5)"]),
            "[TIMEOUT] %s:%d" % (self.DOCTORED_NAME, numbers["    return handle.wait(timeout=30)"]),
            "[TIMEOUT] %s:%d" % (self.DOCTORED_NAME, numbers["    sock.settimeout(2.0)"]),
            "[CEILING] %s:%d" % (self.DOCTORED_NAME, numbers["    case.assertLess(waited_ms, 50.0)"]),
            "[CEILING] %s:%d" % (self.DOCTORED_NAME,
                                 numbers["    case.assertLessEqual(elapsed, 2.0, 'too slow')"]),
            "[CEILING] %s:%d" % (self.DOCTORED_NAME,
                                 numbers["    case.assertTrue(duration_ms < 900, 'too slow')"]),
            "[CEILING] %s:%d" % (self.DOCTORED_NAME, numbers["    if waited_ms > 50.0:"]),
            "[CEILING] %s:%d" % (self.DOCTORED_NAME, numbers["    if measured_ms >= 900:"]),
            "[CEILING] %s:%d" % (self.DOCTORED_NAME,
                                 numbers["    case.assertLessEqual(op_ms, TIME_BUDGET_MS)"]),
        ]
        found, _problems = self._violations()
        self.assertEqual(expected, [item.split(": ", 1)[0] for item in found],
                         "the doctored module did not come back with exactly these sites:\n%s"
                         % bounded(found, window=len(found) + 1))

    def test_a_criterion_that_cannot_be_parsed_is_red(self):
        self._inject(self.BROKEN_NAME, self.BROKEN)
        found, _problems = self._violations()
        self.assertTrue(any(item.startswith("[PARSE] %s:" % self.BROKEN_NAME) for item in found),
                        "an unparsable module has to be named:\n%s" % bounded(found))

    def test_the_two_known_traps_stay_green(self):
        self._inject(self.TRAPS_NAME, self.TRAPS)
        text = self.text_of(self.TRAPS_NAME)
        self.assertIn("timeout=self.timeout", text)
        self.assertIn("time.sleep(", text)
        self.assertEqual([], [item for item in self._violations()[0] if self.TRAPS_NAME in item],
                         "a fixture string or a payload script was mistaken for a criterion taking"
                         " time:\n%s" % bounded(self._violations()[0]))

    def test_the_floor_and_the_count_shaped_side_stay_green(self):
        self._inject(self.FLOOR_NAME, self.FLOOR)
        found, _problems = self._violations()
        self.assertEqual([], [item for item in found if self.FLOOR_NAME in item],
                         "the floor / count-shaped side is legal and it was judged red:\n%s"
                         % bounded(found))


    def test_a_new_clock_read_beside_an_exempt_site_is_red(self):
        victim = self.VICTIMS[0]
        appended = self.text_of(victim).rstrip("\n") + "\n\ndef extra():\n    import time\n" \
            "    return time.time()\n"
        self._patch(victim, appended)
        found, _problems = self._violations()
        self.assertIn("[CLOCK] %s:%d" % (victim, len(appended.splitlines())),
                      [item.split(": ", 1)[0] for item in found],
                      "a second clock read in the same file has to be named:\n%s" % bounded(found))

    def test_an_exemption_whose_site_moved_away_is_red(self):
        victim = self.VICTIMS[0]
        self._patch(victim, self.text_of(victim).replace("sent = time.perf_counter()", "sent = 0.0"))
        found, problems = self._violations()
        self.assertEqual([], [item for item in found if victim in item],
                         "with the site gone there is no violation to name:\n%s" % bounded(found))
        self.assertTrue(any(victim in problem and "registers count=1" in problem for problem in problems),
                        "a stale exemption has to be named with both numbers:\n%s" % bounded(problems))


    def test_the_machine_half_may_read_time_and_a_stray_criterion_may_not(self):
        half = "tests/run_all_collect.py"
        self._patch(half, self.text_of(half).rstrip("\n") + "\n\n\ndef when():\n    import time\n"
                                                        "    return time.monotonic()\n")
        found, _problems = self._violations()
        self.assertEqual([], [item for item in found if half in item],
                         "the machine half was judged:\n%s" % bounded(found))
        stray = "tests/test_995_a_stray_criterion.py"
        self._inject(stray, ["def when():", "    import time", "    return time.monotonic()"])
        found, _problems = self._violations()
        self.assertTrue(any(item.startswith("[CLOCK] %s:3:" % stray) for item in found),
                        "the same shape in a criterion has to be named:\n%s" % bounded(found))


class DoctoredRegistryTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.findings, cls.scanned = scan(ROOT)

    def _problems(self, machine_half=None, trees=None, exemptions=None):
        return registry_problems(ROOT, self.findings, machine_half=machine_half, trees=trees,
                                 exemptions=exemptions)

    def test_a_carve_out_that_covers_nothing_or_is_empty_is_red(self):
        problems = self._problems(machine_half={"run_all_harness.py": "the machine half, honestly"})
        self.assertTrue(any("run_all_harness.py" in problem and "covers nothing" in problem
                            for problem in problems),
                        "a carve-out that covers nothing has to be named:\n%s" % bounded(problems))
        problems = self._problems(machine_half={"run_all_nowhere.py": "the machine half, honestly"})
        self.assertTrue(any("run_all_nowhere.py" in problem and "not in the tree" in problem
                            for problem in problems),
                        "a carve-out for a module that is not there has to be named:\n%s"
                        % bounded(problems))
        problems = self._problems(machine_half={"run_all_collect.py": "   "})
        self.assertTrue(any("run_all_collect.py" in problem and "reason is empty" in problem
                            for problem in problems),
                        "an empty reason has to be named:\n%s" % bounded(problems))

    def test_a_machine_half_module_outside_the_self_test_tier_is_red(self):
        problems = self._problems(machine_half={"test_106_the_appearance_leaves_the_ordinary_answer.py":
                                                "pretend this one is the machine half"})
        self.assertTrue(any("SELF_TEST_ONLY" in problem for problem in problems),
                        "a criterion that is not a self-test module cannot be the machine half:\n%s"
                        % bounded(problems))

    def test_a_payload_tree_that_is_gone_or_holds_a_criterion_is_red(self):
        problems = self._problems(trees={})
        self.assertTrue(any("nobody declares this tree" in problem for problem in problems),
                        "an undeclared tree has to be named:\n%s" % bounded(problems))
        problems = self._problems(trees={"a_tree_that_is_not_there": "pretend it is a payload tree"})
        self.assertTrue(any("a_tree_that_is_not_there" in problem and "not in the tree" in problem
                            for problem in problems),
                        "a payload tree that is gone has to be named:\n%s" % bounded(problems))
        inner = os.path.join(ROOT, SURFACE_DIR, "blender", "test_hidden_criterion.py")
        with open(inner, "w", encoding="utf-8") as handle:
            handle.write("def nothing():\n    return None\n")
        self.addCleanup(os.remove, inner)
        problems = self._problems()
        self.assertTrue(any("test_hidden_criterion.py" in problem for problem in problems),
                        "a criterion hiding outside tests/*.py has to be named:\n%s" % bounded(problems))

    def test_an_exemption_whose_reason_or_rule_is_wrong_is_red(self):
        problems = self._problems(exemptions={("tests/test_78_physics_fences.py", "CEILING", "x"): (1, "")})
        self.assertTrue(any("reason is empty" in problem for problem in problems),
                        "an empty reason has to be named:\n%s" % bounded(problems))
        problems = self._problems(exemptions={("tests/test_78_physics_fences.py", "SLOW", "x"): (1, "why")})
        self.assertTrue(any("SLOW" in problem and "not one of this criterion's rules" in problem
                            for problem in problems),
                        "an unknown rule id has to be named:\n%s" % bounded(problems))
        problems = self._problems(exemptions={("tests/not_there.py", "CLOCK", "x"): (1, "why")})
        self.assertTrue(any("tests/not_there.py" in problem and "not in the tree" in problem
                            for problem in problems),
                        "an exemption pointing at a file that is gone has to be named:\n%s"
                        % bounded(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
