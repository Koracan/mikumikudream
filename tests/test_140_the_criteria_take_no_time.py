#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/*.py -- the criteria take no time and bound no duration-shaped reading
"""「一条判据的结论不许取决于这台机器当时有多忙」——这条口径由**机器**来判，不靠人记。

判的是**判据那一半的源码形状**（`tests/*.py` 里除去机器那半的那些模块，含它们借用的 helper）：
一条新写下来的墙钟上界、一次 `time.*`、一个交给超时参数的时长，当场红。判决与这台机器当时多忙
无关（它只读源码），所以它住在**自检档**（`mise run test --tier self-test`），快档与全量档都不收它。

## 三条规则（判 AST，不判文本）

* **[CLOCK] 取时间**：读这台机器的钟 —— `time.*`（含 `monotonic` / `perf_counter` /
  `process_time` / `time_ns` / `gmtime` 那一族）、`datetime` 的现在时刻（`datetime.now` /
  `utcnow` / `today` / `date.today`）、`os.times()`、`timeit`；以及 `sleep`。别名也算：
  `import time as t` / `from time import sleep as nap` / `from datetime import datetime`
  之后那种写法都认得出来。
* **[TIMEOUT] 把一个时长交给超时参数**：任何调用里名为 `timeout` / `read_timeout` /
  `write_timeout` / `connect_timeout` / `send_timeout` / `recv_timeout` / `wait_timeout` /
  `join_timeout` / `idle_timeout` / `stall_timeout` 的关键字参数，或者 `settimeout()` /
  `setdefaulttimeout()`。唯一允许的字面量是 `None`（"阻塞到那件事真的发生" —— 那一刻的界只有
  runner 那道停滞检测）。
* **[CEILING] 给一个时长型读数设上界**，三种形状（都判 AST）：
  * `assertLess` / `assertLessEqual`：被比较的两边**任一边**是时长型读数；
  * 别的断言里那一条 `<` / `<=` 的比较（`assertTrue(x < LIMIT)`、`assertFalse(x >= LIMIT)`；
    `not` 也翻过来），要求是"它必须落在某个上界之内"；
  * **失败条件那一族**：`if` / `elif` 的**失败条件**（分支里在 `problems.append(...)` 或 `raise`）
    里那一条 `>` / `>=`，且**左边**是时长型读数 —— `if reading_ms > LIMIT: problems.append(...)`。
    这是本仓写上界**最常用**的写法，看不见它等于给守卫留一条**成句的**旁路（lead 的裁定）。
  断言的**判词串**（`"… took %.1fs …"`）不算数：判的是被比较的那两个表达式。

**判的是调用与断言，不是文本**：散文（注释/docstring）、发给产品跑的载荷脚本、夹具里逐字写着的
产品调用（假 ninja 夹具里逐字写着的那句 `errors="replace", timeout=self.timeout`）、产品自己的限额
（`client_timeout_ms` 那几处）都是**字符串**，AST 里没有对应的节点，因此不会误报；下面两条腿
各带反证（真树里那几处载荷脚本 + 一份写着两个已知陷阱的假模块）。

## 扫面、机器那半、豁免

* **扫面** = `<repo>/tests/*.py` 里除去**机器那半**的那些模块，**加上它们借用的 helper**（helper 与
  判据同住一层，所以它自动在射程内 —— 借来的东西不许把时钟从后门带回来）。判据只能从这一层被收集
  （runner 的 glob 就是 `tests/*.py`），所以 `tests/` 下的子目录是**载荷/夹具树**，逐棵登记在
  `PAYLOAD_TREES` 里、带理由，并且**双向**判（登记的树必须还在、树里不许长出判据、`tests/` 下
  多出一棵没人登记的树也红）。
* **机器那半**（`run_all*.py` 与判它自己的那几条自检模块，今天 11 个）由 `MACHINE_HALF` 这张**名单**划出：
  它们可以读时间（读数属于测量），但**读数不许变成判决**（`[PERF]` 那种「a hint, not a verdict」的
  通道由 `test_run_all_perf` 钉住）。名单**双向**判：登记项必须真的存在、理由非空、而且**今天真的
  还得覆盖东西**（一份什么都不覆盖的划出就是一张空白通行证 ⇒ 红）；登记的那些 `test_*.py` 还必须
  是自检档那张表里的模块（`SELF_TEST_ONLY`）并且源码里真的写着 `SELF-TEST-MODULE:` 标记。
* **具名豁免**（`EXEMPT_SITES`）：今天 8 行，两个来路 —— ①票 06 Class 5 收下来的**定义型**站点
  （`test_122` 的采样时刻 ×2、`test_78` 的 `step_seconds` 浮点尺子 ×3）；②失败条件那条新口子
  露出来的三处**定义/前提**（`test_114` 的器械跨度前提、`test_114` 与 `test_122` 各一处的
  `ONE_GRID_MS` 定义族）。它们不是负载断言，所以不许被误报，也不许因为它们把面放宽。每一条都带
  **站点**（文件 + 规则 + 那一行的原文）与理由，并按**条数**双向判：站点挪了/没了（实测 0 条）红，
  同一份文件里多出一处新的取时间**也**红（豁免只覆盖它自己那一行，不是一张文件级的通行证）。

## 两条腿都在

* **真树那条腿是裁决**：本仓当前这棵树必须干净（0 处违规 + 0 条账目不一致），并自报扫了多少模块、
  机器那半画了哪些出去、豁免收了哪几处（逐处引原文）。本仓曾经有一族「结论被机器忙闲左右」的判据
  （census `load-verdict-inventory.md`），这条判据是它们的收口。
* **副本上的逐条故障**：每条规则都真的能红并点名 `文件:行`（喂一份写着各种坏形状的假模块），地板
  那一侧与两个已知陷阱都真的绿。副本只装判自己要用的那几份（机器那半 + 三处豁免所在的文件），它只是
  故障的载体。

## 名字约定（判据判"这是一个时长读数"的全部口径）

一个名字要**说得出来**自己是时长读数才判。按词切（`_` / camelCase / 非字母数字都算分隔）之后：

* **第一个词**在 `elapsed` / `duration` / `waited` / `lag` / `latency` / `delay` / `spent` 里，或者
* **最后一个词**在 `ms` / `msec` / `millis` / `micros` / `nanos` / `ns` / `us` / `sec` / `secs` / `second` /
  `seconds` / `duration` / `elapsed` / `waited` / `lag` / `latency` / `delay` / `spent` / `time` 里。

**左边那条约定**：比较里"读数是哪一边"只认**左边**（房子的写法把读数写在前面：`reading > LIMIT`、
`assertLess(reading, LIMIT)`）。名字说不出来是时长的（`beats` / `allowance` / `calls` / 单蹦的 `time`）
**不判** —— 这是**写下来的**边界，不是漏判：单蹦的 `time` 在本仓里也当曲线参数用（见 `test_04_eval`）。

## 这条判据**不**判什么（写清楚，一条都不装作判得全）

* **名字说不出来是什么的**：按上面那条约定走（计数、布尔量、字典里那个键名）。
* **读数写在右边**的：`if LIMIT < reading_ms:` 这种反向写法看不见（左边那条约定）。
* **不在判决位置上的比较**：把上界先算成一个布尔量再拿去做判词（`too_slow = reading_ms > LIMIT`；
`if too_slow: problems.append(...)`）看不见；等一个地板的普通表达式
（`enough = seen["running_ms"] >= want_running_ms`，见 `control_port_support` 那条等待）与
`while … < FLOOR` 的等待**本来就不该判**（地板合法），但它们和上面那种写法长得一样 —— 这条界线
是**故意**画成"只有判决位置里的比较才算"的。
* **地板**：写法是 `assertGreater*` / `assertGreaterEqual` 的比较（房子的地板）、
`if reading < FLOOR: problems.append(...)`（"至少等了这么久"没满足）与 `while reading < FLOOR`
（等它出现）。这些都**不判**。反过来说：把地板写成 `assertTrue(reading >= FLOOR)` 这种**比较**会被
判红 —— 判据不猜极性，地板请写成 `assertGreater*`（房子里的写法）。

今天仓里四处「`if` + problems」的上界形状，按上面这条口径的去处写在这里：`test_114` 的
`span_ms * 2 > HIDDEN_MS`（器械自己的前提，定义 vs 定义）与 `test_122` 的
`schedule_lag_max_ms > ONE_GRID_MS`（钟自己的日程承诺 = `ONE_GRID_MS` 定义族）进**具名豁免**；
`test_114` 的 `lag > ONE_GRID_MS` 也是同一条定义族（`lag` 就是产品自报的
`schedule_lag_ms`）⇒ 同样进豁免；只有 `beats >= elapsed * 0.6` 左边是**计数**，留在报告外
（真树那两条反证臂就钉着这几行）。
"""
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

import run_all_collect  # noqa: E402 —— 自检档那张表（机器那半的登记项要对得上它）
import tmp_root  # noqa: E402 —— 用例的 scratch 只有一处

SURFACE_DIR = "tests"
#: 扫面至少得有这么多模块，这条判据才不是空转（真树今天 221）。
SURFACE_FLOOR = 200
#: 判词里最多列几处（读数族那个形状：条数 + 指针 + 一个小窗）。
WINDOW = 8
#: 那一句自检标记（runner 认的就是这一句）。本模块自己带一份，别处不许再抄第二份。
SELF_TEST_MARK = "SELF-TEST-MODULE:"

# ================================= 一、三条规则 =================================

#: [CLOCK]：`模块 -> 那个模块里被禁的名字`（属性可以写成两段：`datetime.datetime.now`）。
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
#: `from datetime import datetime` 之后 `datetime.now()` 这种写法：这两段名字要被当成**模块**看。
MODULE_LIKE = {"datetime": ("datetime", "date"), "time": ()}

#: [TIMEOUT]：超时参数那一族的名字。
TIMEOUT_PARAMETERS = ("timeout", "read_timeout", "write_timeout", "connect_timeout", "send_timeout",
                      "recv_timeout", "wait_timeout", "join_timeout", "idle_timeout", "stall_timeout")
#: [TIMEOUT]：把时长交给**方法**的那两处（位置参数）。
TIMEOUT_METHODS = ("settimeout", "setdefaulttimeout")

#: [CEILING] 的**名字约定**（判据的全部口径，写下来就这一份）：一个名字要"说得出来"自己是时长读数。
#: 按词切（`_ms` / camelCase / 非字母数字都算分隔）之后：**第一个词**在 DURATION_HEADS 里，
#: 或者**最后一个词**在 DURATION_TAILS 里，它才算。说不出来的名字（`beats` / `allowance` /
#: `calls` / 单蹦的 `time`）**不判** —— 这是**写下来的**边界，不是漏判。
DURATION_HEADS = ("elapsed", "duration", "waited", "lag", "latency", "delay", "spent")
DURATION_TAILS = ("ms", "msec", "millis", "micros", "nanos", "ns", "us", "sec", "secs", "second",
                  "seconds", "duration", "elapsed", "waited", "lag", "latency", "delay", "spent",
                  "time")
#: 单独一个词、说不出来自己是什么的名字：不判（`time` 在本仓里也当曲线参数用，见 test_04_eval）。
AMBIGUOUS_NAMES = ("time",)
#: [CEILING]：上界那一族的断言（地板那一族 `assertGreater*` **不在**禁列）。
UPPER_BOUND_ASSERTS = ("assertLess", "assertLessEqual")
#: 取反（`assertFalse(...)` / `not (...)` 把比较翻过来）。
NEGATED = {ast.Lt: ast.GtE, ast.LtE: ast.Gt, ast.Gt: ast.LtE, ast.GtE: ast.Lt}

#: 全部规则号（豁免表里的规则必须是这几个之一）。
RULES = ("CLOCK", "TIMEOUT", "CEILING", "PARSE")


def words(name):
    """一个标识符切成词：`per_call_ms` / `waitedMs` / `elapsed` 都切成可比的词。"""
    for part in re.split(r"[^0-9A-Za-z]+|(?<=[a-z0-9])(?=[A-Z])", name):
        if part:
            yield part.lower()


def is_duration_name(name):
    """按**名字约定**（DURATION_HEADS / DURATION_TAILS / AMBIGUOUS_NAMES）判这个名字算不算时长读数。"""
    parts = list(words(name))
    if not parts:
        return False
    if len(parts) == 1 and parts[0] in AMBIGUOUS_NAMES:
        return False
    return parts[0] in DURATION_HEADS or parts[-1] in DURATION_TAILS


def duration_name(node):
    """这个表达式里第一个"按名字约定算时长读数"的名字（名字 / 属性 / 字典键 / 关键字），没有 => None。"""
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


def attribute_chain(node):
    """`a.b.c` -> ["a", "b", "c"]；不是名字/属性链 => None。"""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return list(reversed(parts))
    return None


def imports_of(tree):
    """`import x as y` 与 `from m import n as k` 两张别名表（规则要认得出借来的名字）。"""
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
    """这个调用点落在哪个模块的哪个名字上 -> (模块, 属性链)；认不出来 => (None, None)。"""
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
    """[CLOCK]：这个调用点在读钟/睡吗 -> 判词，否则 None。"""
    module, attribute = resolve_call(node.func, modules, names)
    banned = CLOCK_ATTRS.get(module)
    if not banned or attribute not in banned:
        return None
    chain = ".".join(attribute_chain(node.func) or [attribute])
    if attribute.split(".")[-1] == "sleep":
        return "sleeps: %s()" % chain
    return "reads the machine's clock: %s()" % chain


def timeout_why(node):
    """[TIMEOUT]：这个调用点把一个时长交给了超时参数吗 -> 判词，否则 None。"""
    for keyword in node.keywords:
        if keyword.arg in TIMEOUT_PARAMETERS and not is_none(keyword.value):
            return "hands a duration to %s=" % keyword.arg
    chain = attribute_chain(node.func)
    if chain and chain[-1] in TIMEOUT_METHODS and node.args and not is_none(node.args[0]):
        return "hands a duration to %s()" % chain[-1]
    return None


def assert_operands(node):
    """一条断言里被比较的那两个表达式（`assertLess(a, b, msg)` 的 msg 不算）。"""
    if len(node.args) >= 2:
        return [node.args[0], node.args[1]]
    named = [keyword.value for keyword in node.keywords if keyword.arg in ("first", "second")]
    return named if len(named) == 2 else None


def ceiling_why(node):
    """[CEILING]：这条断言给一个时长型读数设了上界吗 -> 判词，否则 None。

    三种形状（都判 AST，靠**名字约定** + 操作符 + 读数在哪一侧，不猜极性）：
      * `assertLess*`：两边任一边是时长型读数（"它必须小于某个上限"）；
      * 别的断言里那一条 `<` / `<=`（`assertFalse` 与 `not` 把要求翻过来 —— "断言
        `x >= LIMIT` 为假"说的就是 `x < LIMIT`）；
      * 别的断言里那一条 **`>` / `>=`、且左边那个是时长型读数**（"它必须超过某个上限"）。
        这一条是照 lead 的裁定加的：判词队列那种形状（`if reading > LIMIT: problems.append(...)`）
        是本仓写上界的常用写法，看不见它就等于给守卫留了一条**成句的**旁路。地板请写成
        `assertGreater*`（房子的写法）—— 写成比较的地板这一条会判红，理由见 docstring。
    """
    chain = attribute_chain(node.func)
    name = chain[-1] if chain else None
    if name in UPPER_BOUND_ASSERTS:
        operands = assert_operands(node)
        if not operands:
            return None
        for operand in operands:
            shaped = None if isinstance(operand, ast.Constant) else duration_name(operand)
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
            for operand in (item.left, item.comparators[0]):
                shaped = None if isinstance(operand, ast.Constant) else duration_name(operand)
                if shaped:
                    return ("%s puts an upper bound on the duration-shaped reading %r (the requirement"
                            " is the negation)" % (name, shaped))
        elif operator in (ast.Gt, ast.GtE):
            #   要求是"它必须超过某个上限"：读数是**左边**那个（房子的写法把读数写在前面）
            shaped = None if isinstance(item.left, ast.Constant) else duration_name(item.left)
            if shaped:
                return ("%s demands the duration-shaped reading %r come in *over* a bound" % (name,
                                                                                            shaped))
    return None


def verdict_bodies(tree):
    """哪些 `if` / `elif` 的分支在**攒判词**（`problems.append(...)` / `raise`）-> {id(node)}。

    一趟**后序**算出来（对每个 `if` 再 walk 一遍它自己的子树在大模块上是平方的）。只有这种分支里
    那一条比较才是**失败条件**（"它超了"）：等一个地板的普通表达式
    （`enough = seen["running_ms"] >= want_running_ms`，见 control_port_support 那条等待）与
    `while … < FLOOR` 的等待都**不算** —— 地板合法，而"等着地板出现"不是判决。
    """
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


def failure_ceiling_why(node):
    """[CEILING]：这条 `if` / `elif` 的**失败条件**给一个时长型读数设了上界吗 -> 判词，否则 None。

    形状 = `>` / `>=` 且**左边**是时长型读数（`if reading_ms > LIMIT: problems.append(...)`）。
    反面（`if reading_ms < FLOOR: problems.append(...)`）是**地板**，不判 —— 那正是"至少等了这么久"。
    """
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
    shaped = None if isinstance(tested.left, ast.Constant) else duration_name(tested.left)
    if shaped:
        return ("the failure condition bounds the duration-shaped reading %r above" % shaped)
    return None


def module_findings(rel, text):
    """一个模块里的全部发现 -> [(规则, 行号, 那一行的原文, 判词)]。解析不了 => 一条 [PARSE]。"""
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        return [("PARSE", exc.lineno or 1, "", "cannot be parsed: %s" % exc)]
    modules, names = imports_of(tree)
    verdict = verdict_bodies(tree)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            why, rule = clock_why(node, modules, names), "CLOCK"
            if why is None:
                why, rule = timeout_why(node), "TIMEOUT"
            if why is None:
                why, rule = ceiling_why(node), "CEILING"
            if why is not None:
                found.append((rule, node.lineno, "", why))
        elif isinstance(node, ast.If) and id(node) in verdict:
            why = failure_ceiling_why(node)
            if why is not None:
                found.append(("CEILING", node.test.lineno, "", why))
    return sorted(found, key=lambda item: (item[1], item[0]))


# ================================= 二、扫面与三张名单 =================================

#: 机器那半：**逐模块**登记（名单法）。它可以读时间（读数属于测量），但它不许把读数当判决。
#: 两条纪律：①名单里的每一项今天必须真的还得覆盖点东西（否则它就是一张空白通行证）；
#: ②登记的那些 `test_*.py` 必须是自检档那张表里的模块、且源码里真写着自检标记。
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

#: 载荷/夹具树：`tests/` 下的子目录**不是**判据（runner 只从 `tests/*.py` 这一层收集），它们与
#: "载荷脚本字符串"同类：交给产品/工具去跑的代码。逐棵登记、带理由，并且双向判。
PAYLOAD_TREES = {
    "blender": "载荷脚本：这一段是**给 blender 跑的**（abc_check.py / empty_session_probe.py 由那台机器"
               "执行），判据只读它写下的产物。",
    "fake_mmdbridge_for_tests": "假 mmdbridge：它模拟的是**产品那一侧**的导出桥（被产品当脚本跑，也被"
                                " test_27_collect_semantics 当替身导入），里面写的是产品自己的调用形状。",
    "fake_ninja_for_tests": "假 ninja：测试机器拿它冒充 ninja（run_all_harness 把 -t deps 那次调用指到"
                            "它），它与判据之间隔着一次子进程。",
}

#: 具名豁免：票 06 Class 5 收下来的那几处**定义型**站点（键 = 文件 + 规则 + 那一行的原文）。
#: 值 = (条数, 理由)。双向判：实测条数必须逐字对上（站点挪了/没了红，多出一处新的也红）。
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

#: 真树里**逐字写着**的已知文本陷阱（票 03 / 票 06 清点过的）：它们是字符串，不是调用。
#: 这条前提双向判：那一串得真的还在（陷阱挪走了要说出来），而且它所在的模块必须是干净的。
TEXT_TRAPS = (
    ("tests/test_122_the_beat_clock_keeps_its_schedule.py", "time.sleep(%.3f)"),
    ("tests/test_98_mcp_can_act.py", "__import__('time').sleep(%r)"),
    ("tests/test_101_the_queued_request_gets_its_answer.py", "t = time.time()"),
)


def surface_files(root):
    """扫面 = `<root>/tests/*.py` 里除去机器那半的那些模块（helper 与判据同住一层，自动在射程内）。"""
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
    """扫一遍那棵树的判据那一半 -> (发现, 扫过的模块)。发现 = (规则, 文件, 行号, 行原文, 判词)。"""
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
    """一份模块的发现（判词里带行原文）：真树那条腿拿它钉"已知陷阱所在的那几份是干净的"。"""
    lines = text.splitlines()
    found = []
    for rule, line, _text, why in module_findings(rel, text):
        source = lines[line - 1].strip() if 0 < line <= len(lines) else ""
        found.append((rule, rel, line, source, why))
    return found


def tree_names(root):
    """`tests/` 下的子目录（`__pycache__` 不算）：它们必须逐棵登记在 PAYLOAD_TREES 里。"""
    tests = os.path.join(root, SURFACE_DIR)
    return sorted(name for name in os.listdir(tests)
                  if os.path.isdir(os.path.join(tests, name)) and name != "__pycache__")


def self_test_marker(text):
    """源码里那一句自检标记在不在**注释**里（正文里的字符串不算 —— 与 runner 那边的读法同族）。"""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#") and SELF_TEST_MARK in stripped:
            return stripped
    return None


def registry_problems(root, findings, machine_half=None, trees=None, exemptions=None):
    """三张名单**双向**对账 -> [判词]。空表 = 全对得上。

    `findings` 是这个根上已经扫好的发现（judge() 与用例都只扫一遍：这份判据在一棵树的两百多个
    模块上跑，每次账目都对帐一遍就是白付几秒）。
    

    * 豁免：规则号认得、理由非空、文件还在、实测条数逐字对上（含"一处都不剩"）；
    * 机器那半：文件还在、理由非空、**今天真的还得覆盖点东西**，登记的那些 `test_*.py` 还必须
      在自检档那张表里且源码里真写着自检标记；
    * 载荷/夹具树：树还在、里面有 .py、里面**没有**判据；`tests/` 下多出没人登记的树也红。
    """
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
    """走一遍那棵树 -> (违规, 豁免用到几处, 账目不一致, 扫过的模块)。

    违规 = (规则, 文件, 行号, 判词)：豁免表点到的站点不算违规；账目不一致是名单自己烂了。
    """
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
    """条数 + 一个小窗 + 指针（读数族那个形状：多了也不刷屏）。

    判词里点名的每一处都是 `文件:行`（或那条登记），多的进"还有 N 处"那一行；指针是跑到它的命令。
    """
    lines = ["%d item(s):" % len(items)]
    lines.extend(items[:window])
    if len(items) > window:
        lines.append("... and %d more%s" % (len(items) - window,
                                           "" if pointer is None else " (%s)" % pointer))
    return "\n".join(lines)


class TheCriteriaHalfTest(unittest.TestCase):
    """真树那条腿（裁决）+ 证据面：这三条规则今天在这棵树上真的成立。"""

    #: 真树里**左边是计数**的比较与**等一个地板**的表达式（今天真的写着这些行）：判据不许报它们。
    #: 这是 lead 点名要的反证臂那一半：名字约定说不出来是时长的名字、以及"等着地板出现"的表达式，
    #: 都不进报告（地板合法；而"读数在哪一侧"这件事由**左边**这条约定说清楚）。
    COUNT_SHAPED = (
        ("tests/test_114_the_world_keeps_running.py", "if abs(walked - phase_beats) > allowance:"),
        ("tests/test_114_the_world_keeps_running.py", "if beats > expected * 2.5 + 5:"),
        ("tests/test_114_the_world_keeps_running.py", "if beats >= elapsed * 0.6:"),
        ("tests/control_port_support.py",
         'enough = seen["held"] and seen["running_ms"] >= int(want_running_ms)'),
    )

    @classmethod
    def setUpClass(cls):
        #   真树只扫一遍（两百多个模块，一次约四秒）：两条腿判的是同一份读数。
        cls.violations, cls.used, cls.problems, cls.scanned = judge(ROOT)

    def test_the_criteria_half_of_this_tree_takes_no_time(self):
        """本仓当前这棵树必须干净：0 处违规、0 条账目不一致，而且面不许缩、豁免不许空转。"""
        violations, used, problems, scanned = self.violations, self.used, self.problems, self.scanned
        print("[T140] the rule: a criterion's verdict must not depend on how busy this machine is")
        print("[T140] the surface: %s/*.py minus the machine half -> %d module(s) under %s"
              % (SURFACE_DIR, len(scanned), ROOT))
        print("[T140] the rules: [CLOCK] a clock or a sleep / [TIMEOUT] a duration handed to a timeout"
              " parameter / [CEILING] an upper bound on a duration-shaped reading (assertLess* / a"
              " < comparison in an assertion / a > or >= failure condition whose left side is a"
              " duration-shaped reading)")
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
        """证据面：扫面的形状（判据与它们的 helper 同住一层）、条数下限、两处已知文本陷阱真的还在
        真树里且是绿的。"""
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
        """真树里**左边是计数**的比较（test_114 那两处）与**等一个地板**的那条表达式
        （control_port_support 的 `enough = … >= want_running_ms`）今天真的写着，而判据不报它们：
        名字约定说不出来是时长的名字不判，等一个地板的普通表达式也不是判决。"""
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


class DoctoredCopyTest(unittest.TestCase):
    """副本上那条腿：每条规则都真的能红并点名 `文件:行`；地板与两个已知陷阱都真的绿。"""

    #: 副本装的豁免站点所在的文件（那份名单在副本里也得真的覆盖着东西）。
    VICTIMS = ("tests/test_122_the_beat_clock_keeps_its_schedule.py",
               "tests/test_78_physics_fences.py",
               "tests/test_114_the_world_keeps_running.py")

    #: 写着各种坏形状的假模块（行号由它自己算出来，红里点名的就是那些数）。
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
    ]
    #: 地板与**计数**那一侧（全部合法，一条都不许报）：房子的地板断言、写成比较的地板失败条件、
    #: 等一个地板的 `while`、把地板算成布尔量的普通表达式，以及**左边是计数**的比较（test_114 那两处）。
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
    #: 两个已知陷阱：假 ninja 夹具那把**文本**里的 `timeout=`，载荷脚本里的 `time.sleep`。
    #: 它们逐字写着，但一个调用都不是 —— 本该绿。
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
    #: 解析不了的一份：整份文件从扫面里消失是不许发生的。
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
        """往副本里写一份假模块，用例结束时删掉（故障不许漏给下一条用例）。"""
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

    # ---------------------------------- 正控：副本先得干净 ----------------------------------

    def test_the_copy_starts_clean_and_carries_the_exempt_sites_verbatim(self):
        """副本（机器那半 + 两处豁免所在的文件 + 每棵载荷树一个文件）必须干净 —— 下面的红才是注入造的。"""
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

    # ---------------------------------- 反证：三条规则逐条红并点名 ----------------------------------

    def test_a_criterion_that_takes_time_is_red_and_names_every_site(self):
        """写着各种坏形状的假模块 ⇒ 红，逐条规则点名 `文件:行`（钟、睡、交给超时参数的时长、上界）。"""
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
        ]
        found, _problems = self._violations()
        self.assertEqual(expected, [item.split(": ", 1)[0] for item in found],
                         "the doctored module did not come back with exactly these sites:\n%s"
                         % bounded(found, window=len(found) + 1))

    def test_a_criterion_that_cannot_be_parsed_is_red(self):
        """解析不了的一份判据从扫面里整份消失是不许发生的：它自己一条 [PARSE]。"""
        self._inject(self.BROKEN_NAME, self.BROKEN)
        found, _problems = self._violations()
        self.assertTrue(any(item.startswith("[PARSE] %s:" % self.BROKEN_NAME) for item in found),
                        "an unparsable module has to be named:\n%s" % bounded(found))

    def test_the_two_known_traps_stay_green(self):
        """文本陷阱（夹具里那把 `timeout=`、载荷脚本里的 `time.sleep`）一个调用都不是 ⇒ 不许红。"""
        self._inject(self.TRAPS_NAME, self.TRAPS)
        text = self.text_of(self.TRAPS_NAME)
        self.assertIn("timeout=self.timeout", text)
        self.assertIn("time.sleep(", text)
        self.assertEqual([], [item for item in self._violations()[0] if self.TRAPS_NAME in item],
                         "a fixture string or a payload script was mistaken for a criterion taking"
                         " time:\n%s" % bounded(self._violations()[0]))

    def test_the_floor_and_the_count_shaped_side_stay_green(self):
        """地板那一侧（房子的 `assertGreater*`、写成比较的地板失败条件、等一个地板的 `while` 与布尔量）
        与**左边是计数**的比较都比较红：一条都不许报；顺带钉住 docstring 写明的两条**具名边界**
        （先把比较算成布尔量的那一处看不见、判词串里的数不算数 —— 它们在这份夹具里各占一行）。"""
        self._inject(self.FLOOR_NAME, self.FLOOR)
        found, _problems = self._violations()
        self.assertEqual([], [item for item in found if self.FLOOR_NAME in item],
                         "the floor / count-shaped side is legal and it was judged red:\n%s"
                         % bounded(found))

    # ---------------------------------- 反证：豁免不是文件级的通行证 ----------------------------------

    def test_a_new_clock_read_beside_an_exempt_site_is_red(self):
        """豁免只覆盖它自己那一行：同一份文件里多出一处取时间 ⇒ 红并点名那一行。"""
        victim = self.VICTIMS[0]
        appended = self.text_of(victim).rstrip("\n") + "\n\ndef extra():\n    import time\n" \
            "    return time.time()\n"
        self._patch(victim, appended)
        found, _problems = self._violations()
        self.assertIn("[CLOCK] %s:%d" % (victim, len(appended.splitlines())),
                      [item.split(": ", 1)[0] for item in found],
                      "a second clock read in the same file has to be named:\n%s" % bounded(found))

    def test_an_exemption_whose_site_moved_away_is_red(self):
        """豁免点名的那个站点挪走了（实测 0 条）⇒ 名单自己红，点名那条登记与两个数。"""
        victim = self.VICTIMS[0]
        self._patch(victim, self.text_of(victim).replace("sent = time.perf_counter()", "sent = 0.0"))
        found, problems = self._violations()
        self.assertEqual([], [item for item in found if victim in item],
                         "with the site gone there is no violation to name:\n%s" % bounded(found))
        self.assertTrue(any(victim in problem and "registers count=1" in problem for problem in problems),
                        "a stale exemption has to be named with both numbers:\n%s" % bounded(problems))

    # ---------------------------------- 反证：机器那半那条划出 ----------------------------------

    def test_the_machine_half_may_read_time_and_a_stray_criterion_may_not(self):
        """机器那半里多读一次钟 ⇒ 绿（它那一半的读数属于测量）；同形状写进判据里 ⇒ 红并点名。"""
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
    """三张名单的对账本身要能红（拿假名单喂进去，不碰真树）。"""

    @classmethod
    def setUpClass(cls):
        #   真树只扫一遍：下面每条臂只是拿一张假名单喂给同一个对账函数（不重复扫两百多个模块）。
        cls.findings, cls.scanned = scan(ROOT)

    def _problems(self, machine_half=None, trees=None, exemptions=None):
        return registry_problems(ROOT, self.findings, machine_half=machine_half, trees=trees,
                                 exemptions=exemptions)

    def test_a_carve_out_that_covers_nothing_or_is_empty_is_red(self):
        """什么都不覆盖的划出是一张空白通行证；不存在的模块与空理由同样要红。"""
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
        """机器那半里的 `test_*.py` 必须是自检档那张表里的模块（名单法两头对得上）。"""
        problems = self._problems(machine_half={"test_106_the_appearance_leaves_the_ordinary_answer.py":
                                                "pretend this one is the machine half"})
        self.assertTrue(any("SELF_TEST_ONLY" in problem for problem in problems),
                        "a criterion that is not a self-test module cannot be the machine half:\n%s"
                        % bounded(problems))

    def test_a_payload_tree_that_is_gone_or_holds_a_criterion_is_red(self):
        """载荷树双向判：树没了、树里长出判据、`tests/` 下多出没人登记的树，三者都要红。"""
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
        """豁免那两条纪律：理由非空、规则号认得、点名的文件得在（错一个字就红，点名那一条）。"""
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
