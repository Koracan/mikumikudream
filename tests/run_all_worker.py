#!/usr/bin/env python3
"""worker 子进程：一个块一个进程，数窗口冷启、记异配置命中，把结论交回父进程。

它是 tests/run_all.py 拆出来的一层；run_all.py 是入口，把这些名字原样再导出，
所以 `import run_all` 看到的表面与拆分之前一样。
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import unittest

from run_all_collect import (COLD_START_COMMAND_SAMPLE, DEFAULT_PATTERN, FOREIGN_ENV,
                             TimedTextResult, WINDOW_BINARY_NAME, case_name, guarded_suite,
                             class_id, holder_cases, iter_cases, module_names, module_suite,
                             subtest_of, tier_modules, transcript_of)
from run_all_plan import (declaration_of, partition_digest, partition_problems, sources_digest)
from run_all_report import flat_reason, reason_first_line
from run_all_subtree import subtree_line, this_block_is_held

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


# ==================================== 子进程：一个模块一个进程 ====================================


class ForeignBinaryWatch(object):
    """被测物不是本次配置的产物时，跑它的结论不算数 —— 这里只记“谁被执行了”。"""

    def __init__(self, binaries):
        self.binaries = [os.path.normcase(os.path.abspath(path)) for path in binaries]
        self.hits = []

    def note(self, argv):
        if isinstance(argv, (list, tuple)):
            if not argv or not isinstance(argv[0], str):
                return
            squashed = os.path.normcase(os.path.abspath(argv[0]))
        else:
            squashed = os.path.normcase(str(argv).strip().strip('"'))
        for path in self.binaries:
            if path not in self.hits and (squashed == path or path in squashed):
                self.hits.append(path)

    def install(self):
        # 换上的必须还是个**类**：标准库里有人 subclass subprocess.Popen（例如 asyncio 那条链），
        # 换成函数会让那些 import 直接 TypeError。只在真的有异配置产物时才装。
        real = subprocess.Popen
        watch = self

        class Watched(real):
            def __init__(self, *args, **kwargs):
                watch.note(args[0] if args else kwargs.get("args"))
                super().__init__(*args, **kwargs)

        subprocess.Popen = Watched


class WindowColdStartCounter(object):
    """窗口冷启的账：**真的**数进程启动，不是按耗时估的。

    数的那条缝就是窗口二进制被 spawn 的那一刻（`subprocess.Popen`），所以「一次窗口调用 =
    一次冷启」在结构上成立，而不是靠约定。认的是**可执行文件名**，因此不依赖跑它那台机器的
    PATH / 环境变量 —— 这条判据在任何机器上数的是同一件事。
    """

    def __init__(self):
        self.count = 0
        self.commands = []

    def note(self, argv):
        if not isinstance(argv, (list, tuple)) or not argv or not isinstance(argv[0], str):
            return
        if os.path.basename(argv[0]) != WINDOW_BINARY_NAME:
            return
        self.count += 1
        if len(self.commands) < COLD_START_COMMAND_SAMPLE:
            self.commands.append(" ".join(str(a) for a in argv))

    def install(self):
        real = subprocess.Popen
        watch = self

        class Counted(real):
            def __init__(self, *args, **kwargs):
                watch.note(args[0] if args else kwargs.get("args"))
                super().__init__(*args, **kwargs)

        subprocess.Popen = Counted


def write_report(path, payload):
    """一块那份现场：**就地**截断 + 写 + flush —— **不做** tmp + os.replace。

    为什么原子替换在这条路上是错的（实测，不是推理）：os.replace 在 Windows 上走
    MoveFileEx(..., REPLACE_EXISTING)，它要拿到**目标那个名字的 delete 权限**；而这个落点是一个
    indexer / AV / watcher 随手会打开的长期目录（build/test-tmp/run-all/）—— 只要有一个持有者没给
    delete（普通 open(..., "rb") 就不给），替换就当场 PermissionError: [WinError 5]。现场每跑**一条
    用例**就要重写一次，于是这件事从「罕见」变成「一趟几千次」；撞上一次就把这一块整个带走，而这一块
    的判词于是变成「worker 死了」—— 那与这些用例判什么毫无关系。实测：这样按住目标文件时 os.replace
    失败、就地写照样成功。

    原子替换在这条路上**买不到任何东西**：这份现场唯一的读者是父进程，而父进程读它的时刻是那个块的
    进程**已经结束之后**（communicate 回来了）—— 「读者看见半截文件」这件事不可能发生，它防的是一个
    没有人能观察到的中间状态。今天真正要防的是「一次写坏掉就把块带走」，那件事由 SceneWriter 兜住：
    写盘失败只记一笔、不杀块（见那里的注释）。被硬杀恰好落在这一次写的中间时这一格会是个空文件，
    读的人按「没有现场」处理（与「这一块什么都没交回来」同形）—— 窗口是一次 write 的长度。
    """
    if not path:
        return
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False))
        handle.flush()


def read_report(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


class TranscriptStream(object):
    """unittest 与用例自己打印的东西的落点：**既进内存，也立刻落到转录文件上**。

    内存那份照旧并进交回父进程的 report（结果文件里逐模块的转录就是它）；磁盘那份是给「块再也交
    不回任何东西」的那几种死法留的现场 —— 所以每写一次 flush 一次：硬杀与 `os._exit` 都不会替你
    flush，而恰恰是它们最需要这份东西留下来。
    """

    def __init__(self, handle=None, path=None):
        self._memory = io.StringIO()
        self._handle = handle
        self.path = path

    def write(self, text):
        if not isinstance(text, str):
            text = str(text)
        self._memory.write(text)
        if self._handle is not None:
            self._handle.write(text)
            self._handle.flush()
        return len(text)

    def writelines(self, lines):
        for line in lines:
            self.write(line)

    def flush(self):
        if self._handle is not None:
            self._handle.flush()

    def getvalue(self):
        return self._memory.getvalue()

    def isatty(self):
        return False


class SceneWriter(object):
    """一块**自己**那份现场：整跑不向块问任何事，块边跑边写。

    写盘这件事**不许变成判决**（这条口径与整族一致）：现场 / 转录写不进去时记一笔、接着跑 ——
    一台机器当时按着哪个文件，不该决定这些用例判什么。

    两份产物，落点都在唯一那个 scratch 根下（`scene_dir()` 那个目录）：

      * **现场**（`--_report` 那个 JSON）：块一起来就写第一份，交清单时写第二份，之后**每条用例
        一开始就重写一次**（`case` 那一格 = 它正跑在哪一例）。于是块非零退出 / 被杀 / 自杀时，
        父进程读到的那一份**就是它最后写下的那一份**，「死在哪一例」不必问任何人。
      * **转录**（同目录、同主干、`.transcript.txt`）：unittest 的 verbose 行与用例自己打印的东西
        流式写下去，写一次落一次盘。

    `begin()` 里就把转录**建出来**是为了指针不撒谎：父进程写下的 transcript= 那个路径从块一起来
    就存在，哪怕这一块在收清单之前就死了（那时它是个空文件）。
    """

    def __init__(self, report_path, token=None):
        self.report_path = report_path
        self.transcript_path = transcript_of(report_path) if report_path else None
        #   这一趟整跑的身份（父进程交下来的 --_run）：它进**每一份**现场，于是父进程分得清
        #   「这是这一趟写的」与「这是上一趟留在同一个名字上的」—— 后者绝不能被当成这一块的账。
        self.token = token
        self.base = {}
        self._handle = None
        #: 写不进去的地方（现场 / 转录）。**不杀块**，但也不许静默：它进最终那份现场（父进程把
        #: 它写进结果文件）与**真正的** stderr（父进程捕获得到，于是「连最终那份都没写出去」时，
        #: 结果文件里仍然有一句能查的话）。
        self.problems = []

    def begin(self):
        """块一起来：建转录、写第一份现场（这时还不知道自己管哪些用例）。

        第一份现场就带上这一趟的身份：哪怕这一块在收到用例清单之前就死，磁盘上那一份也说得清
        它是**谁**写的。
        """
        if not self.report_path:
            return
        self._open_transcript()
        self.base = {"run_token": self.token}
        self.rewrite(status="starting", pid=os.getpid())

    def start(self, payload):
        """交清单：从这一刻起「这一块管哪些用例」在磁盘上了。"""
        self.base = dict(payload, run_token=self.token)
        self.rewrite()

    def note_case(self, name):
        """这一块**正在跑**哪一例：只由 startTest 调用（一条用例开始写一次）。

        为什么**不**在 stopTest 里把它清掉：unittest 的 stopTest 挂在 TestCase.run 的 finally
        上，所以「一条用例把整块带走」（例如它自己 `os._exit`、或者它抛了一个 unittest 不接的
        异常）都会先经过 stopTest —— 清掉就等于把「它死在那一例」这件事擦掉。于是这一格的语义
        是**「它最后一次说自己正在跑的那一例」**：块死在一条用例里时它正是那一例，块没跑到任何
        用例时它是空的。
        """
        if not self.base:
            return
        self.rewrite(case=name)

    def finish(self, payload):
        self.base = dict(payload, run_token=self.token)
        self.rewrite()

    def rewrite(self, **fields):
        """重写这份现场。**写不进去不杀块**：这一块要交的是那些用例的判决，不是这一格。"""
        try:
            write_report(self.report_path, dict(self.base, **fields))
            return True
        except OSError as exc:
            self._note_problem("the block scene (%s)" % self.report_path, exc)
            return False

    def _note_problem(self, what, exc):
        """一处写盘写不进去：**不杀块**，但也不许静默。

        一条消息只记一次（一趟几千次写不该刷屏）：它进最终那份现场（父进程写进结果文件，读的人
        在那一块那一段里看得到 [BLOCK-SCENE]），同时往**真正的** stderr 打一句 —— 那不是被
        unittest 那支流接管的 stderr，而是父进程捕获得到的那一支，所以「连最终那份现场都没写出去」
        时（那时 self.problems 谁也拿不到）结果文件里仍然有一句能查的话。
        """
        note = "%s could not be written: %s: %s" % (what, type(exc).__name__, exc)
        if note in self.problems:
            return
        self.problems.append(note)
        if sys.__stderr__ is not None:
            try:
                sys.__stderr__.write("[WARN] %s\n" % note)
                sys.__stderr__.flush()
            except (OSError, ValueError):
                pass      # 连报一句都写不出去：那就只剩最终那份现场里那一笔

    def stream(self):
        """转录的写入口（unittest 的 stream 与用例自己的 print 都往这里走）。"""
        return TranscriptStream(self._handle, self.transcript_path)

    def close(self):
        if self._handle is not None:
            self._handle.close()
            self._handle = None

    def _open_transcript(self):
        """把转录那个文件开出来（缺省是空文件）。

        开不出来（有人按着它、落点被别的东西占住、……）**也不杀块**：转录还有内存那一份，交回去的
        那份 report 里带着整段，结果文件照样读得到它 —— 丢的只是「流式落盘」这一半（那样硬杀时就
        只剩空文件），所以这件事要被点名。
        """
        if not self.transcript_path:
            return
        parent = os.path.dirname(self.transcript_path)
        try:
            if parent:
                os.makedirs(parent, exist_ok=True)
            self._handle = open(self.transcript_path, "w", encoding="utf-8", newline="\n")
        except OSError as exc:
            self._handle = None
            self._note_problem("the block transcript (%s)" % self.transcript_path, exc)


def scene_result(scene):
    """一个**绑定了这一块现场**的 result 类：一条用例开始时把现场重写一次。

    只加这一件事 —— 逐用例耗时、跳过、子测试那套语义一个字都不动（它继承 TimedTextResult）。
    为什么是工厂而不是模块级类加一个类属性：一个进程一块、只有一个现场，这件事写在类型上，
    不靠调用方记得装。
    """

    class _SceneResult(TimedTextResult):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.scene = scene

        def startTest(self, test):
            super().startTest(test)
            self.scene.note_case(case_name(test))

    return _SceneResult


def verdict_record(case, subtest, reason):
    """一条判决记录：`case` 是**判决落在哪条用例上**，`subtest` 是它落在哪一条子测试里（只影响打印）。"""
    return {"case": case, "subtest": subtest, "reason": reason}


def verdict_records(case, reason, cases):
    """result 交回来的一条判决 -> 报告里的**若干条**判决记录。

    判决落在**哪条用例**上只有三种来源，都收口在这里：
      * 子测试（`with self.subTest(...)`）：外层用例 —— 它属于它，不是另一条用例；
      * 类 / 模块级的结论（`setUpClass (mod.Class)` 那种 holder）：那一层**所有**用例各一条；
      * 普通用例：它自己。

    这是「一条用例一行 + [RUN] 五个计数」那份账的**唯一入口**。名字在这里并回收集名单里的名字，
    否则按名字查判决的那一层会把这条判决记在「查不到的用例 = 通过」上，一条真的失败就此从账上消失。
    """
    owners = holder_cases(case, cases)
    if owners is not None:
        return [verdict_record(owner, "", reason) for owner in owners]
    subtest = subtest_of(case)
    if subtest is not None:
        return [verdict_record(subtest[0], subtest[1], reason)]
    return [verdict_record(case_name(case), "", reason)]


def verdict_list(items, reason_of, cases):
    """result 的那张表（failures / errors / skipped）-> 报告里那张表。"""
    return [record for item, payload in items
            for record in verdict_records(item, reason_of(payload), cases)]


def parse_shard(text):
    parts = (text or "").split("/")
    if len(parts) != 2:
        return None, None
    try:
        return int(parts[0]), int(parts[1])
    except ValueError:
        return None, None


WHOLE_MODULE_BLOCK = "whole-module"


def plan_items(base, plans):
    """**计划项 = (模块, 块)**。未声明的模块 = 一块（块名 whole-module），执行行为逐字不变。

    块数由**声明**固定，不跟随 -j：-j 只决定工作池有多大，而块是同一个池子里的任务。
    声明坏了的模块也照旧整块跑（它的用例一条不少），只是它的结论记未判定。
    """
    items = []
    for name in base:
        plan = plans.get(name) or {"items": [], "problems": [], "declared": False}
        if plan["declared"]:
            for entry in plan["items"]:
                items.append({"module": name, "block": entry["name"], "cases": list(entry["cases"]),
                              "declared": True})
        else:
            items.append({"module": name, "block": WHOLE_MODULE_BLOCK, "cases": None,
                          "declared": False})
    return items


def partition_drift(module_name, expected, outcome):
    """worker 自己再算一遍分块，与父进程交给它的那一份逐字核对（摘要不同 = 漂移）。

    漂移要红并点名：同一个模块的划分在两个进程里算出来不同，说明它依赖了运行时状态
    （文件、环境变量、时钟……），于是「这一块跑哪些用例」这件事本身是随机的。
    """
    mine = partition_digest(module_name, outcome["blocks"])
    if expected and mine != expected:
        return ["%s: the parent and this worker disagree about the block partition"
                " (parent digest %s, this worker %s): the declaration has to be pure and"
                " independent of run order, otherwise \"which cases this block runs\" is a coin flip"
                % (module_name, expected[:12], mine[:12])]
    problems = partition_problems(module_name, outcome["blocks"], outcome["cases"])
    return ["%s: this worker computed an unusable partition (%s)" % (module_name, problem)
            for problem in problems]


def worker_main(args):
    index, total = parse_shard(args._shard)
    if index is None or total is None or index < 1 or total < 1:
        print("[FAIL] --_shard has the shape i/n (i-th of n): %r" % (args._shard,), file=sys.stderr)
        return 2
    #   块自己那份现场（唯一那个 scratch 根下）：**在下面任何一处可能死的地方之前**就开出来。
    #   「死得看得见」要的正是块**死之前**已经写下的东西：块一起来，转录那个文件就在磁盘上了
    #   （哪怕这一块在收到用例清单之前就死 —— 那时它是个空文件），而每跑一条用例现场重写一次。
    scene = SceneWriter(args._report, args._run)
    scene.begin()
    #   pattern 覆盖时父子算的是**同一份**收集集：worker 走 pattern 收集，否则走档位收集。
    pattern = args.pattern or DEFAULT_PATTERN
    base = module_names(pattern) if args._pattern_override else tier_modules(pattern, args.tier)
    #   **规划只做一次**，就是父进程那一趟（ADR-0027 那一节）。块这一侧不再把整个档的划分重算一遍：
    #   那件事要一个解释器加 import 那几个声明模块，每块 0.48 s，而答案父进程已经有了。块改做两件便宜
    #   的事 —— 核对**规划所依据的那批源码**没变（一次目录扫 + 每份一次 stat），以及问**自己这个模块**
    #   的声明（漂移那一笔，它本来就是按块算的）。
    if total < index:
        print("[FAIL] --_shard %d/%d is out of range (the parent handed out %d block(s))"
              % (index, total, total), file=sys.stderr)
        return 2
    name, block_name = (args._module or "").strip(), (args._block or "").strip()
    if not name or not block_name:
        print("[FAIL] this block was not told what to run (--_module %r, --_block %r): the parent names"
              " the item, the worker only checks it" % (args._module, args._block), file=sys.stderr)
        return 2
    if name not in base:
        print("[FAIL] --_module %s is not one of the %d module(s) this run collects"
              % (name, len(base)), file=sys.stderr)
        return 2
    #   这一批源码与父进程规划时的那一批是同一批吗：不一样 ⇒ 「这一块跑哪些用例」就是一个硬币，
    #   红并点名（有人在一趟跑着的时候改了 tests/）。
    sources = sources_digest(base)
    if sources != (args._sources or ""):
        print("[FAIL] the sources changed while the run was going: the plan the parent made came from %s,"
              " these sources are %s (somebody changed the modules in tests/ while the run was in"
              " progress, so \"which cases this block runs\" is a coin flip)"
              % ((args._sources or "-")[:12], sources[:12]), file=sys.stderr)
        return 2
    declared = args._declared == "1"
    drift = []
    wanted = None
    if declared:
        #   自己这个模块的声明再问一遍，与父进程核对：摘要不同 = 漂移 ⇒ 红并点名，不许静默跑错那一块。
        outcome = declaration_of(name)
        drift = partition_drift(name, args._fp, outcome)
        mine = [entry for entry in outcome["blocks"] if entry["name"] == block_name]
        if not mine:
            drift.append("%s: the parent says this block is %r, and this worker's own declaration of that"
                         " module has no block with that name (blocks: %s)"
                         % (name, block_name, ", ".join(repr(entry["name"]) for entry in outcome["blocks"])
                            or "none"))
        else:
            wanted = set(mine[0]["cases"])
    foreign = [part for part in os.environ.get(FOREIGN_ENV, "").split(os.pathsep) if part]

    suite = module_suite(name)
    # 用例名要在**跑之前**取：unittest 跑完会把 suite 清成 [None, None, ...]，之后再遍历拿不到名字。
    # 类名一起取：类 / 模块级的判决（setUpClass / setUpModule）要按它找回自己管的那几条用例。
    everything = list(iter_cases(suite))
    collected = [case_name(case) for case in everything]
    if wanted is not None:
        ran = [case for case in collected if case in wanted]
    else:
        #   没有声明（或者父进程已经判过它的声明不可用）⇒ 整模块一块，用例一条不少。
        ran = collected
    if drift:
        #   声明与父进程对不上：这一块**不跑**，而且它不交用例名单 —— 让父进程用它计划里那一份点名
        #   （此刻不可信的正是块自己算出来的那一批：写进去就等于拿它给自己点名）。
        scene.start({"status": "drift", "drift": drift, "foreign": foreign,
                     "block": block_name, "module": name, "pid": os.getpid()})
        for problem in drift:
            print("[FAIL] %s" % problem, file=sys.stderr)
        return 2
    classes_of = {case_name(case): class_id(case) for case in everything}
    block_cases = [(case, classes_of.get(case, "")) for case in ran]
    payload = {"module": name, "block": block_name, "pid": os.getpid(), "status": "running",
               "cases": list(ran), "foreign": foreign}
    #   交清单：从这一刻起「这一块管哪些用例」在磁盘上了（父进程从那以后不必再向块问任何事）。
    scene.start(payload)

    watch = ForeignBinaryWatch(foreign)
    if foreign:
        watch.install()
    # 窗口冷启的账：数的是真的进程启动，与 foreign 那个钩子各管一件事，可以叠加。
    cold = WindowColdStartCounter()
    cold.install()
    #   转录要等于“今天那一条 stdout”：用例自己打的东西也算证据，所以连它们一起收进来 ——
    #   只是这一次它同时**落到磁盘上**（block 自己的那份现场），硬杀 / 自杀也留得下。
    stream = scene.stream()
    with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
        #   这一块（以及它起的一切）此刻归谁管：**先说一遍**再跑用例。挂不上去时这一行就是那台
        #   机器上的现场（那种状态下整跑被硬杀会留下窗口），它进这一块的转录，不静默。
        state, held_why = this_block_is_held()
        print(subtree_line(state, held_why), flush=True)
        result = unittest.TextTestRunner(verbosity=2, stream=stream,
                                         resultclass=scene_result(scene)).run(guarded_suite([suite_of(ran, suite)]))
    payload.update({
        "status": "done",
        "run": result.testsRun,
        "ok": result.wasSuccessful(),
        "failures": verdict_list(result.failures, reason_first_line, block_cases),
        "errors": verdict_list(result.errors, reason_first_line, block_cases),
        "skipped": verdict_list(result.skipped, flat_reason, block_cases),
        #   逐条用例的**未判定**（票 load/14）：判据说"这一次判不了"时那一条判决。它与上面三张表
        #   同一份形状（判决 + 它落在哪条用例上，子测试 / 类级 holder 并回去的路也同一处），只是
        #   理由要**整句**留下（短读那条的第一句点名"这一趟的读数"，后面"缺了哪些行"也要跟着走，
        #   所以这里用 flat_reason 而不是 reason_first_line）。
        "not_judged": [record for test, exc in result.not_judged
                       for record in verdict_records(test, flat_reason(str(exc)), block_cases)],
        "case_times": [[case, result.elapsed_of(case)] for case in ran],
        "window_cold_starts": cold.count,
        "window_commands": list(cold.commands),
        "foreign_hits": list(watch.hits),
        "text": stream.getvalue(),
        #   「这一块的现场/转录有几处没写出去」也一并交回去：那是这台机器的事，不是判决，
        #   所以它既不改变任何一条用例的判决，也不许无声无息（见 SceneWriter._note_problem）。
        "scene_problems": list(scene.problems),
    })
    scene.finish(payload)
    scene.close()
    return 0


def suite_of(case_names, suite):
    """只留下这些用例，结构（类 -> 方法）保持原样：块的用例不该被摊平成一张列表。"""
    wanted = set(case_names)
    kept = unittest.TestSuite()
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            inner = suite_of(case_names, item)
            if inner.countTestCases():
                kept.addTest(inner)
        elif case_name(item) in wanted:
            kept.addTest(item)
    return kept


def count_main(names):
    counts = {}
    for name in names:
        try:
            counts[name] = len(list(iter_cases(module_suite(name))))
        except Exception as exc:      # noqa: BLE001 —— 收集不到也是结论（按名字报）
            counts[name] = None
            print("[WARN] cannot collect %s: %s" % (name, exc), file=sys.stderr)
    print("[COUNTS] " + json.dumps(counts, ensure_ascii=False))
    return 0


def count_worker(names):
    """在子进程里数“未跑”的模块有多少条用例：这样父进程不用 import 任何测试模块。

    这里**没有超时**（本票）：那道界是第二道机器级墙钟界，整跑只剩停滞检测一道。
    """
    argv = [sys.executable, os.path.join(HERE, "run_all.py"), "--_count"] + list(names)
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT)
    except (OSError, subprocess.SubprocessError) as exc:
        return {}, "cannot be counted (%s)" % exc
    for line in (proc.stdout or "").splitlines():
        if line.startswith("[COUNTS] "):
            try:
                return json.loads(line[len("[COUNTS] "):]), None
            except ValueError as exc:
                return {}, "cannot be counted (%s)" % exc
    return {}, "cannot be counted (rc=%s)" % proc.returncode
