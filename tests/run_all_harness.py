#!/usr/bin/env python3
"""跑 tests/run_all.py 的夹具：假仓库 + 真 runner 子进程。

判据只从**跑 runner 的那个进程**这条缝看：stdout、退出码、它以结果文件落下的东西。
"""
import ast
import json
import os
import re
import shutil
import subprocess
import sys

import tmp_root

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RUN_ALL = os.path.join(HERE, "run_all.py")
PYTHON = sys.executable
TMP = tmp_root.tmp_dir("run-all-harness")
FAKE_NINJA = os.path.join(HERE, "fake_ninja_for_tests", "fake_ninja.py")

NOW = 1700000000.0
OLD = NOW - 3600.0
NEW = NOW + 3600.0

MODULE_HEAD = """import os
import unittest


class ProbeTest(unittest.TestCase):
"""


def trivial_module(cases=1, pid=False, sleep=0.0):
    body = []
    for index in range(cases):
        body.append("    def test_case_%d(self):" % index)
        if sleep:
            body.append("        import time")
            body.append("        time.sleep(%s)" % sleep)
        if pid:
            body.append('        print("[PID] %d" % os.getpid())')
        body.append("        self.assertTrue(True)")
    return MODULE_HEAD + "\n".join(body) + "\n"


BLOCK_MARK = "# BLOCK-MODULE: block_partition"

#: 一个**声明了块**的假模块：一句 marker + 一个返回完整划分的函数。
#: blocks 是 [(块名, 理由, 用例下标...)]；用例名固定成 test_case_<i>，所以块成员写方法引用。
def blocked_module(blocks=((0, 1), (2,)), cases=3, pid=False, sleep=0.0, head="", body_extra="",
                  declaration=None, mark=True, function_name="block_partition", whole=False,
                  imports=()):
    """声明了块的假模块。blocks 里每一项是 (块名, 理由, 用例下标...)。

    declaration 可以是**函数体**（默认，每个来源行缩进 4 空格），也可以是**整个函数**
    （whole=True，每行顶格）—— 反证「声明函数里起进程 / 写文件」要写 import 和完整的一行
    return，两种形状都要能造出来。mark / function_name 可以被单独改掉：「有 marker 没函数」
    与「有函数没 marker」两半就靠改这一个入口造出来，不是靠手抄两份不同的模块。
    """
    body = [BLOCK_MARK if mark else "", "", "", head, "", "",
            "class ProbeTest(unittest.TestCase):"]
    if pid:
        body.append("    def test_prints_its_pid(self):")
        body.append('        print("[PID] %d" % os.getpid())')
        body.append("        self.assertTrue(True)")
    for index in range(cases):
        body.append("    def test_case_%d(self):" % index)
        if sleep:
            body.append("        import time")
            body.append("        time.sleep(%s)" % sleep)
        body.append("        self.assertTrue(True)")
    if declaration is None:
        declaration = _default_declaration(blocks)
    body.append("")
    body.append("")
    if whole:
        body.extend(declaration)
    else:
        body.append("def %s():" % function_name)
        body.append('    """这三块的产物路径互不相交，也不共享可变状态。"""')
        for line in declaration:
            body.append("    " + line)
    body.append(body_extra)
    header = "import os\nimport unittest\n\nfrom run_all import block\n"
    for extra_import in imports:
        header += extra_import + "\n"
    return header + "\n\n" + "\n".join(line for line in body if line is not None) + "\n"


def _default_declaration(blocks):
    lines = ["return ("]
    entries = []
    for item in blocks:
        name, why = item[0], item[1]
        members = ", ".join("ProbeTest.test_case_%d" % index for index in item[2:]) or "None"
        entries.append('        block(%r, %r, %s),' % (name, why, members))
    lines += entries
    lines.append("    )")
    return lines


def local_imports(text, module_level_only=False):
    """这份源码 import 的**顶层模块名**（只看 import / from … import …，不做解析之外的猜测）。

    `module_level_only=True` 时**跳过函数体里的 import**：那种 import 只在那条路径真的被走到时才
    执行，而假仓库只走它自己那几条路（本仓就有两处：`run_all.py` 起打包那一段才 import
    `portable_support`、锁那条路等等）。那种漂由 builder 自己的用例当场抓 —— 它们真的把入口 /
    runner 跑起来，缺件就在那里红（2026-10-17 那次正是如此）。这里管的是**另一类**：写在模块顶层
    的 import —— 谁 import 这份文件谁就当场死，与走哪条路无关。
    """
    names = set()
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return names
    pending = [tree]
    while pending:
        node = pending.pop()
        if module_level_only and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
            continue
        if isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                names.add(node.module.split(".")[0])
            continue
        pending.extend(ast.iter_child_nodes(node))
    return names


def uncopied_imports(repo, dirs=("tests", "tools")):
    """这份假仓库 **import 得动**吗：它手上每一份文件**模块顶层** import 的**本仓模块**都要在那棵树里。

    规则只有一句：某个顶层名字在本仓的 `tests/` 或 `tools/` 下**有文件**（于是它不是标准库、不是
    第三方），那它在这份假仓库里也必须有一份。**手抄一份清单就会漂** —— 2026-10-17 那次：
    `run_all_collect` 多了一个顶层的 `from not_judged import NotJudged`，两个各自手抄一份清单的
    builder 造出来的假仓库当场在 import 那一句死掉，而它红出来的是**另一个模块**的一整个 16 条红。
    判据（test_tools_mise_clean.EveryFakeRepoHoldsWhatItsFilesImportTest）用这个函数把那种漂点名。

    -> ["<假仓库里的相对路径>: <少掉的名字>"]（空 = 这一份假仓库 import 得动）。
    """
    problems = []
    for folder in dirs:
        base = os.path.join(repo, folder)
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(base, name), "r", encoding="utf-8", errors="replace") as handle:
                text = handle.read()
            for module in sorted(local_imports(text, module_level_only=True)):
                real = [os.path.join(HERE, module + ".py"), os.path.join(ROOT, "tools", module + ".py")]
                if not any(os.path.isfile(item) for item in real):
                    continue                     # 标准库 / 第三方：不是这一份假仓库要管的事
                if not any(os.path.isfile(os.path.join(repo, other, module + ".py"))
                           for other in dirs):
                    problems.append("%s/%s imports %s, and this fake repo does not hold it"
                                    " (the real one is under tests/ or tools/)" % (folder, name, module))
    return problems


#: 假仓库里要清空的那几张表：它们钉的是本仓 tests/ 目录（哪些模块真实存在）与本仓那一份账。
#: 账搬家之后这些表**不再都住在同一份文件里**（窗口那一侧住在 window_ledger.py），所以这里按**表**走、
#: 不按文件挑。
REGISTRY_TABLES = ("FULL_TIER_ONLY", "SELF_TEST_ONLY", "PACKAGE_STAGE_CONSUMERS", "WINDOW_COLD_START_BUDGETS",
                   "WINDOWLESS_HOST_MODULES", "WINDOW_HOST_REASONS", "WINDOW_HOST_CLASSES")


def without_registries(text):
    """这一份源码里出现的那些表清空（不住在这一份里的就跳过：哪张表住哪一份由源码决定）。

    类词表（WINDOW_HOST_CLASSES）一起清空：假仓库只带它自己用的那一类，由夹具装回去 —— 否则"定义了
    一条没有理由用的类别"那条两向判据会把每一份假仓库都判红（那里根本没有那张账）。
    """
    for name in REGISTRY_TABLES:
        if "%s = {}" % name in text:
            continue
        if not re.search(r"(?m)^%s = \{" % name, text):
            continue                          # 这张表不住这一份文件里
        text = re.sub(r"(?ms)^%s = \{.*?\n\}" % name, "%s = {}" % name, text, count=1)
        assert "%s = {}" % name in text, "%s was not cleared" % name
    return text


def register(text, table, name, reason):
    """把一条名单硬塞进 runner 的副本里（像改 PIN_SERIES 那样改常量）。"""
    marker = "%s = {}" % table
    if marker in text:
        return text.replace(marker, '%s = {\n    "%s": "%s",\n}' % (table, name, reason), 1)
    marker = "%s = {" % table
    assert marker in text, "cannot find %s" % table
    return text.replace(marker, '%s = {\n    "%s": "%s",' % (table, name, reason), 1)


def fake_ninja_env_from(repo):
    """夹具里那份假构建图（make_repo 写下的）自动生效，免得每条判据都要记得传 env。"""
    wrapper = os.path.join(repo, "build", "fake-ninja.cmd")
    graph = os.path.join(repo, "build", "fake-graph.json")
    if not os.path.isfile(wrapper):
        return {}
    return {"MMDM_NINJA": wrapper, "FAKE_NINJA_GRAPH": graph}


def fake_ninja_env(repo, targets, deps=None):
    build = os.path.join(repo, "build")
    os.makedirs(build, exist_ok=True)
    graph = os.path.join(build, "fake-graph.json")
    if targets is not None:
        with open(graph, "w", encoding="utf-8", newline="\n") as handle:
            json.dump({"targets": targets, "deps": deps or {}}, handle, ensure_ascii=False, indent=2)
    wrapper = os.path.join(build, "fake-ninja.cmd")
    with open(wrapper, "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write("@echo off\r\n\"%s\" \"%s\" %%*\r\n" % (PYTHON, FAKE_NINJA))
    return {"MMDM_NINJA": wrapper, "FAKE_NINJA_GRAPH": graph}


def render_registry_value(value):
    """名单的值原样写进副本：字符串照旧，元组写成 Python 字面量。

    窗口冷启预算那张表的值是 (预算, 理由)，所以这里不能一律套引号 —— 套上就成字符串，
    runner 里 unpack 就炸（判据红在一个与被测行为无关的地方）。
    """
    if isinstance(value, tuple):
        return "(%s)" % ", ".join(repr(item) for item in value)
    return repr(value)


def apply_registry(text, table, mapping):
    """把一张真的名单装回假仓库的 runner 副本里（判据要的是名单本身在起作用）。"""
    body = "%s = {}" % table
    assert body in text, "the copy has no empty %s" % table
    filled = "%s = {\n" % table + "".join('    "%s": %s,\n' % (key, render_registry_value(value))
                                          for key, value in mapping.items()) + "}"
    return text.replace(body, filled, 1)


#: 整跑那一族文件：run_all.py 是入口，其余是它拆出来的层，外加临时目录那一条
#: （tests/tmp_root.py 是 build/test-tmp/ 的唯一实现；run_all_collect 的锁路径读它）。假仓库要把
#: 整族复制过去，否则那份 run_all.py 在 import 那一句就死了 —— 判据会红在一个与被测行为无关的地方。
RUNNER_PARTS = ("run_all.py", "run_all_graph.py", "run_all_collect.py", "run_all_plan.py",
                "run_all_worker.py", "run_all_report.py", "run_all_lock.py", "tmp_root.py",
                #   下面三份都是「自己住一个文件、由别人 import」的那一类，假仓库里少哪一份，那份 run_all
                #   就在 import 那一句死：not_judged.py 是逐用例那条「这一次判不了」信号的家；
                #   run_all_subtree.py 是「块起的子树」那一层；window_ledger.py 是窗口那一侧的账
                #   （run_all_collect 从它再导出那些名字）。
                "not_judged.py", "run_all_subtree.py", "window_ledger.py")


def runner_family_texts():
    """整族文件的文本（名字 -> 文本）：读 runner 源码的判据与假仓库共用这一份名单。"""
    texts = {}
    for name in RUNNER_PARTS:
        with open(os.path.join(HERE, name), "r", encoding="utf-8") as handle:
            texts[name] = handle.read()
    return texts


def write_runner_family(tests_dir, texts):
    for name, text in texts.items():
        with open(os.path.join(tests_dir, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)


def clear_registries(texts):
    """把钉本仓 tests/ 目录的那几张表清空（假仓库里没有它们点名的模块）。

    整族都过一遍（表可能住在任何一份里），并确认真仓那几张表**都**在某一份里被清空了 ——
    某张表换了住处而这里还在按文件挑，下面那条断言就是抓它的那一下。
    """
    for name, text in list(texts.items()):
        texts[name] = without_registries(text)
    emptied = set()
    for text in texts.values():
        for table in REGISTRY_TABLES:
            if "%s = {}" % table in text:
                emptied.add(table)
    missing = sorted(set(REGISTRY_TABLES) - emptied)
    assert not missing, "these tables were cleared in no runner part at all: %s" % missing
    return texts


def apply_registries(texts, registries):
    """把一张真的名单装回假仓库里持有它的那一份（表住哪一份文件由源码决定，不在这里写死）。"""
    for table, mapping in (registries or {}).items():
        for name, text in list(texts.items()):
            if "%s = {}" % table in text:
                texts[name] = apply_registry(text, table, mapping)
                break
        else:
            raise AssertionError("no runner part holds an empty %s" % table)
    return texts


def apply_edits(texts, edits):
    """逐条改一份**指定的** runner 源码：改的必须是整族里唯一的那一处，否则夹具红。"""
    for old, new in edits:
        hits = [name for name, text in texts.items() if old in text]
        assert len(hits) == 1, "cannot patch it (found in %d runner part(s)): %r" % (len(hits), old)
        texts[hits[0]] = texts[hits[0]].replace(old, new, 1)
    return texts


def patch_repo(repo, edits):
    """就地改**已经造好的**那棵假仓库里的 runner 副本（改的必须是整族里唯一的那一处）。

    与 make_repo 的 edits 同一套断言，区别只是**不再重建**那棵树：判据要在**同一条落点**上跑第二趟
    （上一趟留在那里的产物还在），所以不能把仓库删了重造。
    """
    tests_dir = os.path.join(repo, "tests")
    texts = {}
    for name in RUNNER_PARTS:
        with open(os.path.join(tests_dir, name), "r", encoding="utf-8") as handle:
            texts[name] = handle.read()
    write_runner_family(tests_dir, apply_edits(texts, edits))


def make_repo(name, modules, edits=(), ninja=("mmdm.exe",), gui_exe=False, src="// fake\n",
              registries=None):
    repo = os.path.join(TMP, name)
    shutil.rmtree(repo, ignore_errors=True)
    for part in ("tests", "build", "src"):
        os.makedirs(os.path.join(repo, part))
    texts = apply_edits(apply_registries(clear_registries(runner_family_texts()), registries), edits)
    write_runner_family(os.path.join(repo, "tests"), texts)
    for filename, text in modules.items():
        with open(os.path.join(repo, "tests", filename), "w",
                  encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    src_path = os.path.join(repo, "src", "main.cpp")
    with open(src_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(src)
    os.utime(src_path, (OLD, OLD))
    exe = os.path.join(repo, "build", "mmdm.exe")
    with open(exe, "wb") as handle:
        handle.write(b"not a real exe\n")
    os.utime(exe, (NEW, NEW))
    if gui_exe:
        leftover = os.path.join(repo, "build", "mmdm_gui.exe")
        with open(leftover, "wb") as handle:
            handle.write(b"left over from another configuration\n")
        os.utime(leftover, (OLD, OLD))
    targets = None
    if ninja is not None:
        targets = {name: ["../src/main.cpp"] for name in ninja}
    fake_ninja_env(repo, targets)
    return repo


def runner_argv(repo, *args):
    return [PYTHON, os.path.join(repo, "tests", "run_all.py"),
            "--mmdm", os.path.join(repo, "build", "mmdm.exe"), *args]


def run(repo, *args, **kwargs):
    """跑一趟假仓库的整跑，等它结束 -> CompletedProcess。

    **这里没有超时**（本票）：一次假仓库的整跑要是卡住了，那是 runner 自己那道**停滞检测**的
    事 —— 判据不该在它旁边再放一道自己的界（界只有一道，而且那一道读的是「整跑有没有在推进」）。
    判据要让那道界提前落刀，就走它的环境口子（`$MMDM_TEST_STALL_TIMEOUT`）。
    """
    env = dict(os.environ)
    env.update(fake_ninja_env_from(repo))
    env.update(kwargs.pop("env", None) or {})
    return subprocess.run(runner_argv(repo, *args), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=repo, env=env)


def start(repo, *args, **kwargs):
    """起一份**还没结束**的整跑（判据要的是「第二份撞上第一份」那一刻，所以不能等它跑完）。

    环境与 run() 一模一样（假构建图那条 env 照样生效），所以两条缝读的是同一样东西。

    `stdin=` 是给「整跑被硬杀」那一族留的：整跑原样把它交给块，块再原样交给它起的东西 ——
    于是判据手里有一根**活得过整跑**的管子（写端全关 = 那棵树全不在进程表里了）。
    """
    env = dict(os.environ)
    env.update(fake_ninja_env_from(repo))
    env.update(kwargs.pop("env", None) or {})
    return subprocess.Popen(runner_argv(repo, *args), stdin=kwargs.pop("stdin", None),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace", cwd=repo, env=env)


def finish(proc):
    """等一份 start() 起来的整跑结束 -> (returncode, stdout, stderr)。

    返回的是与 run() 同一种三元组，判据于是能用同一套读法看这两条缝。**这里也没有超时**：
    与 run() 同一条理由 —— 卡住是停滞检测的事。
    """
    stdout, stderr = proc.communicate()
    return proc.returncode, stdout or "", stderr or ""


def result_path(proc):
    for line in (proc.stdout or "").splitlines():
        if line.startswith("[FILE] "):
            return line[len("[FILE] "):].split(" (")[0].strip()
    return None


def result_body(proc):
    path = result_path(proc)
    if not path or not os.path.isfile(path):
        return ""
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def stdout_lines(proc):
    return [line for line in (proc.stdout or "").splitlines() if line.strip()]


def result_line_text(text):
    """从**一段 stdout**里取 [RESULT] 那一行（start/finish 那条缝交回来的是文本，不是一个 proc）。"""
    for line in (text or "").splitlines():
        if line.startswith("[RESULT] "):
            return line
    return ""


def result_line(proc):
    return result_line_text(proc.stdout if hasattr(proc, "stdout") else proc)


def section_names(body):
    return re.findall(r"(?m)^===== (.*) =====$", body)


def module_text(body, name):
    parts = re.split(r"(?m)^===== (.*) =====$", body)
    for index in range(1, len(parts), 2):
        if parts[index] == name:
            return parts[index + 1]
    return ""


ELAPSED_FIELD = re.compile(r"(?<==)\s*[0-9.]+s\b")
JOBS_FIELD = re.compile(r"(?<=jobs=)\d+")

#: 一条 [CASE] 行：稳定前缀 + 模块 + 用例名 + 判决 + 耗时（+ 可选的理由）。
CASE_FIELD = re.compile(r"^\[CASE\] module=(?P<module>\S+) case=(?P<case>\S+) status=(?P<status>\S+) "
                        r"elapsed=(?P<elapsed>\S*)(?: reason=(?P<reason>.*))?$")
#: [RUN] 那一行尾巴上的五个计数（+ 收集到的条数）。
RUN_FIELDS = re.compile(r"cases=(?P<cases>\d+) pass=(?P<pass>\d+) fail=(?P<fail>\d+) "
                        r"error=(?P<error>\d+) skip=(?P<skip>\d+) unknown=(?P<unknown>\d+)$")
#: 有它自己的一行、但**不进 [RUN] 计数**的那种判决：那一块跑的是异配置产物，整个模块不参与
#: 任何计数，所以它的行也不能说「通过」。
NOT_COUNTED_STATUSES = ("not-run",)


def case_rows(body):
    """结果文件里那几行 [CASE]（形状不对的那一行以 {"raw": line} 给出）。"""
    rows = []
    for line in body.splitlines():
        if not line.startswith("[CASE] "):
            continue
        match = CASE_FIELD.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def account(body):
    """**[CASE] 行的账与 [RUN] 的五个计数是不是同一份账**。

    「按 [CASE] 行 grep 失败会不会漏」就落在这里：[RUN] 数出来的每一个判决都必须有它自己的那一行，
    反过来一行也不许多（cases= 是收集到的条数），判决取值也只能是那五种（加 not-run，它不进计数）。

    -> {"rows": [...], "counts": {...}, "problems": [...]}
    """
    rows = case_rows(body)
    run = [line for line in body.splitlines() if line.startswith("[RUN] ")]
    match = RUN_FIELDS.search(run[0]) if run else None
    counts = match.groupdict() if match else None
    problems = []
    if counts is None:
        return {"rows": rows, "counts": None,
                "problems": ["there is no [RUN] line to check the [CASE] rows against"]}
    have = {}
    for row in rows:
        if "raw" in row:
            problems.append("this line is not shaped like a [CASE] row: %s" % row["raw"])
            continue
        have[row["status"]] = have.get(row["status"], 0) + 1
    if len(rows) != int(counts["cases"]):
        problems.append("the [RUN] line says cases=%s while the file holds %d [CASE] line(s)"
                        " (every case has exactly one line)" % (counts["cases"], len(rows)))
    for status, wanted in sorted(counts.items()):
        if status == "cases":
            continue
        if have.get(status, 0) != int(wanted):
            problems.append("[RUN] says %s=%s while %d [CASE] line(s) say status=%s"
                            % (status, wanted, have.get(status, 0), status))
    for status in sorted(have):
        if status not in counts and status not in NOT_COUNTED_STATUSES:
            problems.append("%d [CASE] line(s) say status=%s, which is neither one of the five counts"
                            " on [RUN] nor a declared not-counted status" % (have[status], status))
    return {"rows": rows, "counts": counts, "problems": problems}


def normalise(body):
    """去掉头、每个 [BLOCK] 行、每个 [PERF] 行、**所有耗时字段**与**并发度那一格** —— 剩下的应当与并行度无关。

    与并行度一起变的就四样：每个块的 `[BLOCK]` 整行（pid / 耗时）、`[RUN]` / `[CASE]` /
    `[STAGE]` 行里的 `elapsed=` 那一格，`[RUN]` 上的 `jobs=`（那是**实际**并发度，
    不是用例集合的一部分 —— 它是旋钮，判据比的是结论），以及**每个 `[PERF]` 整行**。转录里
    unittest 自己的 “Ran N tests in …s” 同样与并行度无关地要去掉。

    `[PERF]` 为什么与 `[BLOCK]` / `[STAGE]` 同等待遇（票 06）：**它的有无取决于负载**。一块离目标
    只有几毫秒时，在 `-j 1` 下没超、在 `-j N` 下超了 —— 这种块一次有一次没有，那不是结论变了。所以
    「结论与并行度无关」这条不变量（`-j 1` 与 `-j N` 归一化后逐行等价）要求整行剔除它；行里的耗时与目标两格
    本来也被 `elapsed=` 那一刀顺带去掉。

    块名与块数**不在**这个名单里：它们由模块的声明固定，不跟随 -j，所以它们必须留在归一化
    之后的结果里 —— 否则「块数不随 -j 变」这条不变量就没有被比对过。
    """
    lines = []
    in_header = True
    for line in body.splitlines():
        if in_header:
            if line == "[RESULT-BEGIN]":
                in_header = False
            continue
        if line.startswith("[BLOCK] ") or line.startswith("[STAGE] ") or line.startswith("[PERF] "):
            continue
        if re.match(r"^Ran \d+ tests? in ", line):
            continue
        lines.append(JOBS_FIELD.sub("<jobs>", ELAPSED_FIELD.sub("<elapsed>", line)))
    return lines
