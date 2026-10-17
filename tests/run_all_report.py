#!/usr/bin/env python3
"""记录器与判词：给人读的文本与机器可读的 JSONL 同源，逐行渲染，按块聚成模块的结论。

它是 tests/run_all.py 拆出来的一层；run_all.py 是入口，把这些名字原样再导出，
所以 `import run_all` 看到的表面与拆分之前一样。
"""
import json
import os
import subprocess
import sys
import time

#   COMPARE_NOTE 一起进口：run_all.py 把这些名字原样再导出（那条表面没变），而头部那一格用的是
#   COMPARE_CELL —— 同一份声明的两种渲染，两处读的仍是一份声明。
from run_all_collect import (BLOCK_LOG_TAIL_CHARS, BLOCK_LOG_TAIL_LINES, COMPARE_CELL, COMPARE_NOTE,
                             DEFAULT_PATTERN, RESULTS_DIRNAME, STAGE_MARK,
                             WINDOW_COLD_START_BUDGETS, buckets_text, case_count,
                             perf_target_note, perf_target_text, read_tail, run_label,
                             squash_lines, stall_timeout_text)
from run_all_graph import fmt_time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def reason_first_line(text):
    """一条失败/出错理由的第一行：traceback 里最后一个顶格的“异常头”那一行。"""
    lines = [line for line in (text or "").rstrip().splitlines()]
    for line in reversed(lines):
        if line and not line[0].isspace():
            return line.strip()
    for line in reversed(lines):
        if line.strip():
            return line.strip()
    return "(no reason text)"


def flat_reason(text):
    return " ".join(str(text or "").split())


def verdict_label(item):
    """一条判决的**签名**：用例名 + 子测试描述。

    子测试是「它落在哪一条子测试里」，不是「另一条用例」—— 判决属于外层用例（item["case"]），
    描述只跟着这一行走，于是 [FAIL] / [ERROR] / [SKIP-CENSUS] 三处照旧看得到是哪一个子测试。
    """
    return ("%s %s" % (item["case"], item.get("subtest") or "")).strip()


def utc_stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def result_path(tier, jobs):
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    return os.path.abspath(os.path.join(ROOT, RESULTS_DIRNAME,
                                        "%s-%s-j%d.txt" % (stamp, tier, jobs)))


def jsonl_path(path):
    """机器可读的那一份：与人读的那份**同一个记录器**产出，只是换一种渲染（一条记录一行）。

    文件名只换后缀 ⇒ 两份一定指的是同一次运行（同一个 UTC 戳 / 同一档 / 同一个并发度）。
    """
    return os.path.splitext(path)[0] + ".jsonl"


def block_membership_diff(ran, planned):
    """这一块**实际跑过**的用例与**父进程计划给它**的那些，差在哪（只看集合，不看顺序）。

    一个块的契约是它的**成员集合**，不是成员的书写顺序：worker 跑的是 unittest 的收集顺序，
    而声明里写的顺序只是作者读起来顺不顺。于是

      * 完全一致（顺序可能不同）⇒ 不是问题，不记 diff；
      * 多出来的那几条 = 它跑了**别人块**的用例；
      * 少掉的那几条 = 它**漏跑**了自己块的用例。

    两种都记进 entry["wrong_cases"]，由 wrong_cases_note() 逐条点名。
    """
    planned_set = set(planned)
    ran_set = set(ran)
    extra = [case for case in ran if case not in planned_set]
    missing = [case for case in planned if case not in ran_set]
    return extra, missing


def unattributed_verdicts(entry):
    """这一块记下的判决里，**落不到它自己任何一条用例上**的那些。

    账是「一条用例一行」：每条记下的判决都要有它自己的那一行。落不到用例上的名字只有一个
    归宿 —— 这一块的结论作废（见 classify），因为既不能丢（丢了就是「[RUN] 数出来的失败在
    [CASE] 行里找不到」），也不能凭空多出一行（没有这样一条用例）。
    """
    names = set(entry["cases"])
    found = []
    for status, items in (("fail", entry["failures"]), ("error", entry["errors"]),
                          ("skip", entry["skipped"]), ("not-judged", entry.get("not_judged") or [])):
        for item in items:
            if item["case"] not in names:
                found.append({"status": status, "case": item["case"],
                              "subtest": item.get("subtest") or "", "reason": item["reason"]})
    return found


def unattributed_note(item):
    """一条落不到任何用例上的判决怎么念：名字（含子测试）+ 判决 + 它自己的理由。"""
    detail = (" " + item["subtest"]) if item["subtest"] else ""
    return "%s%s (%s): %s" % (item["case"], detail, item["status"], item["reason"])


def block_is_dead(rc, report):
    """这一块**死掉了**没有：它没有交回一份完整的账（`status=done`）就是死了。

    父进程手上唯一能问的东西就是块自己最后写下的那一份现场 —— 非零退出、被杀、连用例清单都没交
    回来，三种都落在这一条上。**这不是判决**：判决是「这一块的用例记未判定」，那件事由 classify 与
    module_account 管；这里只说「它没交出账，所以现场值得收回来」。
    """
    return bool((report or {}).get("status") != "done" or rc != 0)


def died_on_text(block):
    """这一块**死在哪一例** —— 结果的三个取值，名字就是判词：

      * `<用例名>`：块自己那份现场最后一次重写时说「正在跑的就是这一例」。那一次重写发生在这一例
        **开始**的时候（unittest 的 stopTest 挂在 finally 上，所以死在一条用例里时它也来不及说
        「这一条结束了」），所以它的意思是**它最后停在的那一例** —— 它到底跑完了没有，看那一块转录
        尾巴里这一行有没有 `... ok`；
      * `-`：它一条用例都还没开始跑（或者它根本没死：块好好跑完了也走这一格）；
      * `none`：它连用例清单都没交回来（现场里没有 cases 那一格）—— 一例都点不了名。

    读的是**块自己写下的**那一份现场（`report["case"]`），不是父进程的计划：被硬杀的块来不及回答
    任何问题，可它早就把答案写在磁盘上了。
    """
    if not block.get("handed_back_cases"):
        return "none"
    return block.get("case") or "-"


def died_on_clause(block):
    """判词里「死在哪一例」那半句：只有**真的死了**的块才有这半句。

    三种情况下不说：这一块没死（比如「跑错了块」那种结论作废的块照旧是 rc=0、账也交回来了）、
    它停下时没有用例在跑（`-`）、它连清单都没交回来（`none` —— 那种情况说**另一件事**：
    「它从来没把用例清单交回来」，那一句与 block_lines 里那句是同一件事的两种说法，
    但这一句是**判词**那一半：丢掉清单的块，它那几条用例连名字都点不出来，所以理由里要说清
    这一点，否则 [CASE] 行上那句「它为什么未判定」读起来像一次普通的死亡（票 load/03）。
    """
    if not block.get("dead"):
        return ""
    where = died_on_text(block)
    if where == "none":
        return "; it never handed back its case list"
    return "" if where == "-" else "; it died while it was on %s" % where


def block_log_tail(path):
    """这一块**自己那份转录**的尾巴（读不到就是空：现场少一截不是判决，也绝不抛）。

    人读那份旁边就挂着整块转录，机读那份只有这一小截 —— 拿着机读那份的人也该答得出「红的时候
    那一块最后说了什么」。写入端当场读它（那一刻文件还在），不让读者过几天再去追那个路径。
    """
    if not path:
        return ""
    return squash_lines(read_tail(path, BLOCK_LOG_TAIL_LINES, BLOCK_LOG_TAIL_CHARS),
                        BLOCK_LOG_TAIL_CHARS)


def classify(results, plans):
    """每个**块**的结论，再聚成每个模块的结论（一个模块 = 它声明的块）。

    ran / foreign（执行了异配置产物）/ unknown（worker 崩、超时、跑错模块、划分漂移）。
    """
    blocks = {}
    for result in results:
        report = result["report"] or {}
        #   块自己那份现场说的「它正跑在哪一例」（startTest 写下的那一格）：被硬杀 / 自杀的块来
        #   不及回答任何问题，可它早就把答案写在磁盘上了 —— 所以这一格是**读**来的，不是问来的。
        handed_back_cases = isinstance(report.get("cases"), list)
        entry = {"module": result["module"], "block": result["block"], "slot": result["slot"],
                 "rc": result["rc"], "tail": result["tail"],
                 "elapsed": result["elapsed"], "pid": result["pid"],
                 #   「死得看得见」那一半：退出码（rc）、**捕获到的输出**、死在哪一例、那一块的转录。
                 "dead": block_is_dead(result["rc"], report),
                 "output": list(result.get("output") or []),
                 "transcript": result.get("transcript"),
                 "transcript_tail": list(result.get("transcript_tail") or []),
                 #   这一块自己那份转录的尾巴（人读那份有全文，机读那份有这一小截）。
                 "log_tail": block_log_tail(result.get("transcript")),
                 "handed_back_cases": handed_back_cases,
                 "case": report.get("case") or "",
                 #   现场不对劲的地方，两个来源合成一张单子：**块自己**说「我有几处没写出去」，
                 #   **父进程**说「磁盘上那一份不是这一趟写的」。两件都不是判决，都不许静默。
                 "scene_problems": (([result["stale_scene"]] if result.get("stale_scene") else [])
                                    + list(report.get("scene_problems") or [])),
                 #   这一块是不是被**停滞检测**杀掉的（有它自己那一句判词）：有就整块记未判定。
                 "stall": result.get("stalled"),
                 # 崩在收集之前的 worker 交不回用例名，这时用**父进程计划里**那一块的名单点名。
                 "cases": list(report.get("cases") or result["planned_cases"] or []),
                 "text": report.get("text") or "",
                 "skipped": list(report.get("skipped") or []),
                 "failures": list(report.get("failures") or []),
                 "errors": list(report.get("errors") or []),
                 #   逐条用例的**未判定**（票 load/14）：判据说"这一次判不了"时它自己那一条判决。
                 "not_judged": list(report.get("not_judged") or []),
                 "run": report.get("run") or 0,
                 "given": report.get("module"),
                 "given_block": report.get("block"),
                 "drift": list(report.get("drift") or []),
                 "cold_starts": report.get("window_cold_starts") or 0,
                 "cold_commands": list(report.get("window_commands") or []),
                 "case_times": {name: seconds for name, seconds
                                in (report.get("case_times") or []) if seconds is not None},
                 "hits": list(report.get("foreign_hits") or [])}
        #   这一块**实际跑过**的用例与父进程计划给它的那些差在哪：只看集合，不看顺序
        #   （未声明的模块 = 一块，没有「计划给它的那一份」，那就不比）。
        extra, missing = (((), ()) if result["planned_cases"] is None
                          else block_membership_diff(entry["cases"], result["planned_cases"]))
        #   记下的判决里，**落不到这一块任何一条用例上**的那些（见 unattributed_note）。
        orphans = unattributed_verdicts(entry)
        if entry["stall"]:
            #   停滞检测到界时把它杀掉的块：整块记未判定，判词点名「没有任何新块启动」那件事与那个数。
            entry["status"] = "unknown"
        elif entry["drift"]:
            entry["status"] = "drift"
        elif (entry["given"] not in (None, result["module"])
              or (entry["given_block"] or result["block"]) != result["block"]):
            #   worker 交回的**块**名不是父进程点的那一块 ⇒ 这一块的名字就不能当它跑过的那些
            #   用例的名字用：mismatch。
            entry["status"] = "mismatch"
        elif extra or missing:
            #   一块只跑**自己**那一块的用例：不一致的是**成员集合**，不是成员的**书写顺序**。
            #   worker 跑的是 unittest 的收集顺序，而顺序不归声明管 —— 所以这里比集合，
            #   并且只在真的多了一条（跑了别人块的用例）/ 少了一条（漏跑）时才判 mismatch。
            #   两条都逐条点名：否则「跑错了块」这件事在文件里读不出来。
            entry["wrong_cases"] = (list(extra), list(missing))
            entry["status"] = "mismatch"
        elif orphans:
            #   一条用例一行的账只有在「每一条记下的判决都属于某条用例」时才闭合。落不到用例上的
            #   判决既不能被悄悄丢掉（那正是「[RUN] 说 fail=1、而 [CASE] 行里 0 条 status=fail」
            #   这类 bug），也不该凭空多出一行（没有这样一条用例）。所以这一块的结论作废，逐条
            #   点名（块内用例记未判定，判决自己那一句也照旧念出来）。
            entry["unattributed"] = orphans
            entry["status"] = "unattributed"
        elif report.get("status") != "done" or result["rc"] != 0:
            entry["status"] = "unknown"
        elif entry["hits"]:
            entry["status"] = "foreign"
        else:
            entry["status"] = "ran"
        blocks.setdefault(result["module"], []).append(entry)

    modules = {}
    for name, entries in blocks.items():
        problems = list((plans.get(name) or {}).get("problems") or [])
        first = entries[0]
        merged = {"module": name, "slot": first["slot"], "blocks": entries,
                  "pid": first["pid"], "rc": first["rc"],
                  "tail": first["tail"], "given": first["given"], "drift": first["drift"],
                  "status": first["status"],
                  "cases": [], "text": "", "skipped": [], "failures": [], "errors": [],
                  "run": 0, "case_times": {}, "hits": [],
                  "cold_starts": 0, "cold_commands": [],
                  # 冷启预算按**模块跨块求和**：块数不影响预算的语义，模块才是被预算管的那一层。
                  "elapsed": max(entry["elapsed"] for entry in entries)}
        for entry in entries:
            merged["cases"].extend(entry["cases"])
            merged["text"] += entry["text"]
            merged["skipped"].extend(entry["skipped"])
            merged["failures"].extend(entry["failures"])
            merged["errors"].extend(entry["errors"])
            merged["run"] += entry["run"]
            merged["case_times"].update(entry["case_times"])
            merged["hits"].extend(entry["hits"])
            merged["cold_starts"] += entry["cold_starts"]
            merged["cold_commands"].extend(entry["cold_commands"])
            if entry["status"] == "ran":
                merged["status"] = "ran"
            elif entry["status"] == "foreign":
                merged["status"] = "foreign"
        #   声明坏了 ⇒ 整个模块记未判定：它的用例一条不少地跑了，但结论不作废**不行**，作废。
        if problems:
            merged["status"] = "undeclared"
            merged["declaration_problems"] = problems
        else:
            merged["declaration_problems"] = []
        modules[name] = merged
    #   计划过的模块**每一个都要有一份账**（票 load/03）：连一块结果都没交回来的那个模块也得有
    #   [MODULE] 行与 [CASE] 行，否则它那一条未判定只进计数、没有行能承载 ⇒ 账不闭合。
    for name in plans:
        if name not in modules:
            modules[name] = module_that_handed_back_nothing(name)
    return modules


#: 没有声明块的模块 = 一块，块名就是这一个（与 run_all_worker.WHOLE_MODULE_BLOCK 是同一个名字）。
#: 这一层**不能 import** 那个常量：run_all_worker 反过来 import 这一层。两边不漂由判据钉住
#: （tests/test_run_all_result_file.py 里那一条）。
WHOLE_MODULE_BLOCK_NAME = "whole-module"


def module_that_handed_back_nothing(name):
    """一个模块**一条结果都没交回来**时的账：一份「连块都没答」的模块账。

    今天这条路不可达（每条块都一定会交回一份结果；真没有的话整跑当场崩），但「账要闭合」这条
    不变量不该建立在「不可达」上：那个模块的用例一条也点不出来，而它那一条未判定照样要进
    [RUN] 的计数 —— 给它一行（名字见 unnamed_case_id），于是 [RUN] cases= 与五个计数对得上。
    """
    block = {"module": name, "block": WHOLE_MODULE_BLOCK_NAME, "slot": 0,
             "status": "unknown", "dead": True, "handed_back_cases": False, "case": "",
             "rc": None, "tail": "", "elapsed": 0.0, "pid": None, "stall": None,
             "output": [], "transcript": None, "transcript_tail": [],
             "cases": [], "text": "", "skipped": [], "failures": [], "errors": [], "not_judged": [],
             "run": 0, "case_times": {}, "hits": [], "drift": [],
             "cold_starts": 0, "cold_commands": [], "given": name,
             "given_block": WHOLE_MODULE_BLOCK_NAME}
    return {"module": name, "slot": 0, "blocks": [block], "pid": None, "rc": None,
            "tail": "", "given": name, "drift": [], "status": "no-result",
            "cases": [], "text": "", "skipped": [], "failures": [], "errors": [],
            "run": 0, "case_times": {}, "hits": [], "cold_starts": 0, "cold_commands": [],
            "elapsed": 0.0, "declaration_problems": []}


def worker_death_line(entry):
    """一个块**怎么死的**：退出码 + 最后一行输出 + （点得出来时）它死在哪一例。

    最后一行读的是**两股输出合起来**的尾部（stdout 与 stderr）：块的输出在用例跑起来之后走它自己
    的转录，而死在这些之外的块（连清单都没交回来）就只剩父进程这里捕获到的那一份。
    """
    if entry["rc"] is None:
        how = "would not start"
    else:
        how = "died with rc=%s" % entry["rc"]
    if entry["tail"]:
        how += " (last line: %s)" % entry["tail"]
    return how + died_on_clause(entry)


def block_note(block):
    """一块的结论为什么作废 —— 转录里逐条点名、stdout 的点名、[CASE] 行上的 reason 三处都用这一句。

    同一个事实有三份说法迟早会漂，而「同一件事有两种说法」正是这一族 bug 的土壤：按 [CASE] 行
    读到的判决与 [RUN] 数出来的判决必须是同一份账。
    """
    if block.get("stall"):
        #   整块是**停滞检测**杀掉的：那一句判词自己就说清了「没有任何新块启动」与那个数 ——
        #   而「死在那一例」是块自己写下的（被杀之前），所以它照旧点得出来。
        return block["stall"] + died_on_clause(block)
    if block["status"] == "mismatch":
        return ("worker %d did not run the block it was supposed to (the parent asked for %s / %s,"
                " the child handed back %s / %s%s)"
                % (block["slot"], block["module"], block["block"], block["given"], block["given_block"],
                   wrong_cases_note(block)))
    if block["status"] == "unattributed":
        return ("worker %d handed back %d verdict(s) that belong to no case this block ran (%s)"
                " => which case they belong to is unknown, so this block's verdict is void"
                % (block["slot"], len(block["unattributed"]),
                   "; ".join(unattributed_note(item) for item in block["unattributed"])))
    return "worker %d %s" % (block["slot"], worker_death_line(block))


def skip_census(skipped):
    lines = ["[SKIP-CENSUS] skipped %d (a skip is not a failure; rc is decided only by failures / errors / unknowns)" % len(skipped)]
    if not skipped:
        lines.append("[SKIP-CENSUS]   0: every case in this module really ran")
    for item in skipped:
        lines.append("[SKIP-CENSUS]   %s :: %s" % (verdict_label(item), item["reason"]))
    return lines


class ResultRecorder(object):
    """一次运行的一份记录器。

    **两份产物由同一个记录器产出**：给人看的那份文本与机器可读的那份 JSONL，都是这里同一批
    `record()` 调用的两种渲染。不许两处各拼一份字符串 —— 两处一定会漂，而「最慢的若干条用例」
    「失败/跳过在哪一行」这两个问题正是靠两份一致才答得出来。

    形状（这是**用户看得见的契约**，钉在 tests/test_run_all_result_file.py 里）：

        [RUN]    … 整跑自己的耗时、用例总数、五个计数
        [STAGE]  … 前置阶段：**不管它跑没跑**都有一行（ran=0 时耗时记 0.0s，理由写清为什么没跑）
        [MODULE] … 逐模块：条数、耗时、窗口冷启次数与预算
        [BLOCK]  … **逐块一行**：模块 / 块名 / pid / rc / 耗时 / 用例数
        [BLOCK-DEATH] … **死掉的块多一行**（紧跟它自己的 [BLOCK] 行）：退出码 / 死在哪一例 /
                  捕获到的输出尾部 / 那一块的转录路径（块没死时这一行不出现）
        [PERF]   … **超目标时长的块一行**（提示，不是判据：它不参与任何判决，JSONL 走 kind:"perf"），
                   外加紧跟 [RUN] 的**整跑那一行**（同一通道的第二个生产者：这一趟一共多少块、多少工作量、
                   除以并行度之后的那个下限 —— 见 perf_run_row）
        [CASE]   … **一条用例一行**：稳定前缀 + 模块 + 用例名 + 判决 + 耗时（+ 判决的第一条理由）

    判决那一格与 [RUN] 的五个计数**同源**（module_account）：每一个被数出来的判决都有它自己的一行，
    一行也不多 —— 子测试（`with self.subTest(...)`）归它外层那条用例（理由以子测试的描述开头），
    块 / 模块的结论作废则块内用例逐条记未判定，跑的是异配置产物那一块记 not-run。按 `status=`
    grep 判决于是不会漏也不会多。

    一条用例为什么值得独占一行：今天那一行是 unittest 的 verbose 行（用例名重复三遍、没有耗时，
    而且与用例自己打印的东西混在一起），所以「这次哪 10 条最慢」只能靠写正则啃散文。
    """

    def __init__(self, header):
        self.header = list(header)
        self.run_row = None
        self.perf_run = None
        self.stages = []
        self.modules = []
        self.blocks = []
        self.perfs = []
        self.cases = []
        self.transcripts = []

    def attach_transcripts(self, prologue, blocks):
        """逐模块的转录块（traceback、skip 逐条理由、用例自己的 stdout）挂在**人读**那份后面。

        它们只在文本那份里：JSONL 那份是「一条记录一行」，转录是自由文本，混进去就既不好读
        也不好 grep。要取证走 `--verbose`（stdout）或人读那份。
        """
        self.transcripts = [list(prologue), list(blocks)]

    # ---- 记录：只有这一个入口，两份产物都从它长出来 ----

    def record_run(self, **fields):
        self.run_row = fields

    def record_stage(self, **fields):
        self.stages.append(fields)

    def record_module(self, **fields):
        self.modules.append(fields)

    def record_block(self, **fields):
        self.blocks.append(fields)

    def record_perf(self, **fields):
        self.perfs.append(fields)

    def record_perf_run(self, **fields):
        """整跑那一行：与块那一行**同一条通道**（也是 kind:"perf"），但它说的是整趟的账，不是某一块。"""
        self.perf_run = fields

    def record_case(self, **fields):
        self.cases.append(fields)

    # ---- 渲染 ----

    def text_lines(self):
        lines = ["[HEADER]"]
        lines += ["%s = %s" % (key, value) for key, value in self.header]
        lines.append("[RESULT-BEGIN]")
        if self.run_row is not None:
            lines.append(format_run_row(self.run_row))
        #   整跑那一行紧跟在 [RUN] 后面：那一行说「这一趟判了什么」，这一行说「这一趟一共多少工作量、
        #   除以并行度之后的下限是多少」—— 两个数挨着才看得出墙钟是被总量顶住的还是被尾巴顶住的。
        if self.perf_run is not None:
            lines.append(format_perf_run_row(self.perf_run))
        lines += [format_stage_row(item) for item in self.stages]
        by_module = {}
        for row in self.cases:
            by_module.setdefault(row["module"], []).append(row)
        blocks_by_module = {}
        for row in self.blocks:
            blocks_by_module.setdefault(row["module"], []).append(row)
        perfs_by_module = {}
        for row in self.perfs:
            perfs_by_module.setdefault(row["module"], []).append(row)
        for module in self.modules:
            name = module["module"]
            lines.append(format_module_row(module))
            for row in blocks_by_module.get(name, []):
                lines.append(format_block_row(row))
                #   **死得看得见**：死掉的那一块紧跟它自己的 [BLOCK] 行后面多一行（退出码、死在
                #   哪一例、捕获到的输出尾部、那一块的转录路径）。活着的块不多这一行。
                if row.get("dead"):
                    lines.append(format_block_death_row(row))
            #   超目标的那几块紧跟在它们自己的 [BLOCK] 行后面：那一行说「它花了多久」，这一行
            #   说「它超了没有」，两块挨在一起才读得出「超的是哪一块」。
            for row in perfs_by_module.get(name, []):
                lines.append(format_perf_row(row))
            for row in by_module.get(name, []):
                lines.append(format_case_row(row))
        for block in self.transcripts:
            for chunk in block:
                lines.extend(chunk)
        lines.append("[RESULT-END]")
        return lines

    def jsonl_lines(self):
        lines = [json.dumps({"kind": "header",
                             "fields": {key: value for key, value in self.header}},
                            ensure_ascii=False)]
        if self.run_row is not None:
            lines.append(json.dumps({"kind": "run", **self.run_row}, ensure_ascii=False))
        if self.perf_run is not None:
            lines.append(json.dumps({"kind": "perf", **self.perf_run}, ensure_ascii=False))
        for item in self.stages:
            lines.append(json.dumps({"kind": "stage", **item}, ensure_ascii=False))
        for module in self.modules:
            lines.append(json.dumps({"kind": "module", **module}, ensure_ascii=False))
        for row in self.blocks:
            lines.append(json.dumps({"kind": "block", **row}, ensure_ascii=False))
        for row in self.perfs:
            lines.append(json.dumps({"kind": "perf", **row}, ensure_ascii=False))
        for row in self.cases:
            lines.append(json.dumps({"kind": "case", **row}, ensure_ascii=False))
        return lines


def format_run_row(row):
    """[RUN] 那一行的形状**一个字也不动**：它的七个格子是两个独立读者按行首/行尾锚定的契约
    （tests/run_all_harness.py 数那五个计数，结果文件的**另一个读者**另有一张自己的字段表）。

    这一票要看的那件事（这一次整跑**产出了什么**）因此不进这一行，而是进**头部那一格**
    `verdict = ...`（见 build_header）：头部按设计是自由键值袋，多一格只是「多了一格」；
    给 [RUN] 加一格会让那两个锚定的读者当场读不到这一行（那正是「静默降级」的另一种写法）。
    """
    return ("[RUN] tier=%s jobs=%s elapsed=%.1fs cases=%d pass=%d fail=%d error=%d skip=%d unknown=%d"
            % (row["tier"], row["jobs"], row["elapsed"], row["cases"], row["passed"],
               row["failed"], row["errored"], row["skipped"], row["unknown"]))


def format_stage_row(item):
    elapsed = "%.1fs" % item["elapsed"] if item["ran"] else "0.0s"
    return ("[STAGE] name=%s ran=%d rc=%s elapsed=%s command=%s why=%s"
            % (item["name"], 1 if item["ran"] else 0, item["rc"], elapsed,
               item["command"] or "(none)", flat_reason(item["why"])))


def format_module_row(module):
    budget = module["cold_start_budget"]
    budget_text = "-" if budget is None else str(budget)
    #   模块行**不带耗时**：块并发之后「模块耗时」不再是一个时长（是 max？是 span？是求和？
    #   都没有意义）。耗时归到每块那一行 —— 那是真正跑过的那一段时间。
    return ("[MODULE] module=%s cases=%d blocks=%d window_cold_starts=%d window_cold_start_budget=%s"
            % (module["module"], module["cases"], module["blocks"],
               module["window_cold_starts"], budget_text))


def format_block_row(row):
    """每块一行：模块 / 块名 / pid / rc / 耗时 / 用例数。**取代**今天的 [WORKER] 行
    （一个进程就是一个块，[WORKER] 的信息是它的子集）。"""
    return ("[BLOCK] module=%s block=%s pid=%s rc=%s elapsed=%.1fs cases=%d"
            % (row["module"], row["block"], row["pid"], row["rc"], row["elapsed"], row["cases"]))


def format_block_death_row(row):
    """一块**死掉**时那一行：模块 / 块名 / 退出码 / 死在哪一例 / 捕获到的输出尾部 / 那一块的转录。

    紧跟在它自己的 [BLOCK] 行后面（与 [PERF] 同一种排法）：[BLOCK] 那一行说「它是谁、跑了多久、
    几例」，这一行说「它是怎么死的、现场在哪」。块没死时这一行**不出现**（正常的跑照旧只有 [BLOCK]）。

    三格都是**读**来的，不是问来的：退出码是父进程手上那个进程的，死在哪一例与输出尾部来自块自己
    写下的现场（被硬杀 / 自杀的块也留得住）。output= 是**单行化**的那几行尾部 —— 多行会把这一行
    切成两半，而它要能被 grep；完整的那几行在同一个块的 [BLOCK-OUTPUT] 那一段里。
    """
    return ("[BLOCK-DEATH] module=%s block=%s rc=%s died_on=%s output=%s transcript=%s"
            % (row["module"], row["block"], row["rc"], row["died_on"],
               row["output"] or "-", row["transcript"]))


def format_perf_row(row):
    """超目标时长的那一块，一行（[PERF] 通道的第一个生产者）。

    一行就要能定位：**谁**（模块 + 块名）、**多久**（这一块自己的墙钟）、**门槛**（生效目标）、
    以及**它是什么**（不参与任何判决）。rc 与用例数一并带上：超目标的那一块常常正是崩了或者
    超时的那一块，那才是最该被点名的一笔。

    这一行**只在结果文件里**：stdout 除汇总行外只允许 [FAIL] / [ERROR] / [UNKNOWN]（有判据钉着），
    而计数也不能进 [RESULT]（那一行必须与并行度逐字相同）。
    """
    return ("[PERF] module=%s block=%s elapsed=%.1fs target=%.1fs rc=%s cases=%d (%s)"
            % (row["module"], row["block"], row["elapsed"], row["target"], row["rc"], row["cases"],
               perf_row_note()))


def perf_row_note():
    """那一行末尾的括注：它是**提示**，不会变成判决。

    生效值被人用环境口子改过时，在这一句里点名那个口子 —— 「这一行报的是这一档实际生效的那个数」
    这句话只有在读的人看得出那个数是谁给的时才完整（头部 perf-target 键读的是同一份判断）。
    """
    override = perf_target_note()
    if override is None:
        return "a hint, not a verdict"
    return "a hint, not a verdict; target overridden by $%s" % override


def format_perf_run_row(row):
    """整跑那一行：**这一趟一共多少工作量**，以及它在 -j 之下的那个下限（[PERF] 通道的第二个生产者）。

    为什么它值得一行：这一通道的第一条（超目标的那一块）量的是**尾巴**，而一趟快档的墙钟通常是**总量**
    顶住的 —— 工作量的和除以并行度就是墙钟的下限，超目标的那几块只是它的一部分。「把一个 76 s 的块搬到
    全量档」与「它真的只省 76 / j 秒」这两件事，只有把总量与尾巴分开说才读得出区别。

    三个数各只有一处来源（一个也不复用 [RUN] 那一行的格子）：blocks 数的是 [BLOCK] 行，work 是那些行
    elapsed 的和，floor 是 work 除以这一趟的并行度。**并行度在这里不重印** —— 它在头部那一格 jobs 里
    只有一个来源；墙钟在 [RUN] 的 elapsed 里，同样只有一处。

    它也在结果文件里而不在 stdout：与块那一行同一条理由（[INFO] / [RESULT] 那一行必须与并行度逐字相同）。
    """
    return ("[PERF] run work=%.1fs blocks=%d floor=%.1fs (a hint, not a verdict)"
            % (row["work"], row["blocks"], row["floor"]))


def format_case_row(row):
    # 耗时真的来自 TimedTextResult 掐的表。没掐到（worker 崩了 / 超时）时写 unknown 而不是编一个数。
    elapsed = "unknown" if row["elapsed"] is None else "%.3fs" % row["elapsed"]
    reason = ""
    if row.get("reason"):
        reason = " reason=%s" % flat_reason(row["reason"])
    return ("[CASE] module=%s case=%s status=%s elapsed=%s%s"
            % (row["module"], row["case"], row["status"], elapsed, reason))


def wrong_cases_note(entry):
    """块名对得上但**用例名单**对不上时，把多跑 / 漏跑的那几条点名。

    「一块跑了别人块的用例」这件事在结果文件里必须读得到：只写一句「跑错了块」不够，
    要写清是哪几条。
    """
    pair = entry.get("wrong_cases")
    if not pair:
        return ""
    extra, missing = pair
    parts = []
    if extra:
        parts.append("it also ran %d case(s) that are not this block's: %s" % (len(extra), ", ".join(extra)))
    if missing:
        parts.append("it did not run %d case(s) of this block: %s" % (len(missing), ", ".join(missing)))
    return "; " + "; ".join(parts)


def block_lines(entry):
    lines = ["----- %s / %s -----" % (entry["module"], entry["block"])]
    if entry["status"] == "foreign":
        lines.append("[NOT-RUN] not run: it executed %s, and that is not a target of this configuration => this block's verdict is void"
                     "(rebuild: mise run build, the GUI needs MMDM_QT_ROOT)"
                     % ", ".join(entry["hits"]))
    elif entry["status"] == "drift":
        note = "; ".join(entry["drift"])
        lines.append("[DRIFT] %s: the block partition this process computed is not the one the parent planned"
                     " => %d cases unknown in this block" % (note, max(1, len(entry["cases"]))))
        for case in entry["cases"] or ["%s (the case list was not handed back)" % entry["block"]]:
            lines.append("[DRIFT]   %s: %s" % (case, note))
    elif entry["status"] in ("unknown", "mismatch", "unattributed"):
        note = block_note(entry)
        lines.append("[UNKNOWN] %s, %d cases unknown in this block"
                     % (note, max(1, len(entry["cases"]))))
        for case in entry["cases"] or ["%s (the case list was not handed back)" % entry["block"]]:
            lines.append("[UNKNOWN]   %s: %s" % (case, note))
    lines.extend(skip_census(entry["skipped"]))
    for item in entry["failures"]:
        lines.append("[FAIL] %s: %s" % (verdict_label(item), item["reason"]))
    for item in entry["errors"]:
        lines.append("[ERROR] %s: %s" % (verdict_label(item), item["reason"]))
    #   逐条用例的**未判定**（票 load/14）：它的理由与 [CASE] 行那一格同源（module_account 读的
    #   就是这一张表），这里再念一遍是因为转录是"红了先看现场"的那一半。
    not_judged = list(entry.get("not_judged") or [])
    if not_judged:
        lines.append("[NOT-JUDGED] %d case(s) said 'I cannot judge this run' (they are undetermined,"
                     " not judged no)" % len(not_judged))
        for item in not_judged:
            lines.append("[NOT-JUDGED]   %s: %s" % (verdict_label(item), item["reason"]))
    for problem in entry.get("scene_problems") or []:
        lines.append("[BLOCK-SCENE] %s" % problem)
    lines.extend(dead_block_evidence(entry))
    lines.append(entry["text"].rstrip("\n"))
    return lines


def dead_block_evidence(entry):
    """死掉的那一块的两份现场：**捕获到的输出**与它**自己的转录**（各留尾部，全文在两个路径上）。

    这一段的用处就是「重跑一次」不再是唯一的查现场手法：文件里读得到它死前最后写了什么、它当时
    在跑哪一例（[BLOCK-DEATH] 那一行），以及它自己那份转录的尾巴；全文在旁边那个
    `.json` / `.transcript.txt` 里（落点是唯一那个 scratch 根，整跑不删）。
    """
    if not entry.get("dead"):
        return []
    lines = []
    if entry.get("output"):
        lines.append("[BLOCK-OUTPUT] what this block printed outside its own transcript (tail, %d line(s)):"
                     % len(entry["output"]))
        for line in entry["output"]:
            lines.append("[BLOCK-OUTPUT]   %s" % line)
    if entry.get("transcript_tail"):
        lines.append("[BLOCK-TRANSCRIPT] the tail of this block's own transcript (%s);"
                     " the whole transcript is at that path" % (entry["transcript"] or "?"))
        for line in entry["transcript_tail"]:
            lines.append("[BLOCK-TRANSCRIPT]   %s" % line)
    return lines


def module_lines(name, entry):
    lines = ["===== %s =====" % name]
    if entry is None:
        lines.append("[BLOCK] module %s has no result (was it never claimed?)" % name)
        return lines
    if entry.get("declaration_problems"):
        note = "; ".join(entry["declaration_problems"])
        lines.append("[UNDECLARED] %d cases unknown in this module: its block declaration is not usable"
                     % max(1, len(entry["cases"])))
        for problem in entry["declaration_problems"]:
            lines.append("[UNDECLARED]   %s" % problem)
        lines.append("[UNDECLARED]   it ran as ONE block, exactly like a module that declares nothing;"
                     " the verdict is void, not the run")
    if entry.get("cold_start_problems"):
        note = "; ".join(entry["cold_start_problems"])
        lines.append("[OVER-BUDGET] %d cases unknown in this slice" % max(1, len(entry["cases"])))
        for problem in entry["cold_start_problems"]:
            lines.append("[OVER-BUDGET]   %s" % problem)
        if entry["cold_commands"]:
            lines.append("[OVER-BUDGET]   window command samples (first %d): %s"
                         % (len(entry["cold_commands"]), " | ".join(entry["cold_commands"])))
        for case in entry["cases"]:
            lines.append("[OVER-BUDGET]   %s: %s" % (case, note))
    for block in entry["blocks"]:
        lines.extend(block_lines(block))
    return lines


def stage_lines(prestage, fatal):
    if not prestage.get("ran"):
        return []
    head = ("%s prestage failed => short-circuiting the whole run: rc=%s command=%s" if fatal
            else "%s packaging happens exactly once: rc=%s command=%s")
    lines = [head % (STAGE_MARK, prestage.get("rc"), prestage.get("command")),
             "%s elapsed=%.1fs" % (STAGE_MARK, prestage.get("elapsed") or 0.0)]
    lines += [STAGE_MARK + " " + line for line in (prestage.get("output") or "").rstrip().splitlines()]
    return lines


def cold_start_budget(module):
    """这个模块允许起几次窗口进程；不在名单里 = 没有预算（不许它偷偷起窗口）。"""
    entry = WINDOW_COLD_START_BUDGETS.get(module)
    return None if entry is None else entry[0]


def cold_start_over_budget(entry):
    """超过窗口冷启预算 ⇒ 这个模块的结论作废（判据：冷启次数是被判出来的，不是被写的）。

    超预算时逐条点名，让「哪个模块比上一轮更贵」在结果文件里直接读得到。
    """
    name = entry["module"]
    budget = cold_start_budget(name)
    if budget is None or entry["cold_starts"] <= budget:
        return []
    why = WINDOW_COLD_START_BUDGETS[name][1]
    return ["%s started %d windows (budget %d) => this module's verdict is void: the window cold-start count grew from writing "
            "one window launch per assertion; write it as one window call driving a string of ops, with the assertions reading that string's per-op readings; the budget's reason: %s"
            % (name, entry["cold_starts"], budget, why)]


#: 一条 [CASE] 行的判决取值：前五个就是 [RUN] 的五个计数，一一对应；`not-run` 不进任何计数
#: （它那一块跑的是异配置产物：这个模块不参与计数，所以它的行也不能说「通过」）。
COUNTED_STATUSES = ("pass", "fail", "error", "skip", "unknown")
#: 一块**连用例清单都没交回来**时那一行的名字后缀（见 unnamed_case_id）。
NO_CASE_LIST_SUFFIX = "no-case-list"

#: 整跑这一次**产出了什么**（票 load/03）：结果文件的 [RUN] 行、stdout 的 [RESULT] 行、以及整跑
#: 自己的退出码都从这一份说法算出来（一处实现，三处读）。四个取值里没有「绿 / 红」那套词，因为
#: 这一票要的正是把「这一次没有判定」与「判定为否」分开：
#:   * product-red：有 fail / error ⇒ 产品被判为否（退出码 1）；
#:   * no-verdict：没有 fail / error 而有 unknown ⇒ 这一次没产出判定（退出码 3）；
#:   * green：都没有 ⇒ 绿（退出码 0）；
#:   * nothing-ran：打包前置阶段失败，一个模块都没跑就短路了 —— 它走的是**没产出判定**那个码
#:     （3），不是产品红那个：这一跑的前置阶段跑了、失败了，而没有一条用例被判定过。
#:   （`run_verdict` 只管前三个取值：nothing-ran 是短路那条路自己给出来的。）
RUN_VERDICT_GREEN = "green"
RUN_VERDICT_PRODUCT_RED = "product-red"
RUN_VERDICT_NO_VERDICT = "no-verdict"
RUN_VERDICT_NOTHING_RAN = "nothing-ran"


def run_verdict(counts):
    """五个计数 -> 这一次整跑产出了什么。**这一份表就是判决那一格与退出码的唯一来源。**"""
    if counts["fail"] or counts["error"]:
        return RUN_VERDICT_PRODUCT_RED
    if counts["unknown"]:
        return RUN_VERDICT_NO_VERDICT
    return RUN_VERDICT_GREEN


NOT_RUN_STATUS = "not-run"
#: 块的结论作废的那几种：块内用例逐条记未判定（一条也不许写「通过」）。
VOID_BLOCK_STATUSES = ("drift", "mismatch", "unknown", "unattributed")


def module_void_note(entry):
    """整个模块的结论作废时的那一句：声明坏了 / 窗口冷启超预算（两件事各自的判词都已经写好了）。"""
    return "; ".join(list(entry.get("declaration_problems") or []) + cold_start_over_budget(entry))


def block_case_verdicts(block, note):
    """一块**逐条用例**的判决。note 非空 = 这一块的结论作废（没被判过的用例记未判定）。

    一条用例的判决优先：失败 > 出错 > 跳过 > **未判定**（unittest 交回来几条算几条：一条用例里三个
    子测试失败，这一条用例仍然只算**一条**失败的用例 —— 它自己那一行）。

    第四格是票 load/14 的逐用例出口：判据自己说"这一次判不了"（`NotJudged`）时，这一条记
    `unknown`（五个计数里那一个）并带上它自己那一句理由 —— 它既不是失败（不许借产品红那个码），
    也不是通过。**红排在它前面**：一条用例同时有失败与"判不了"时算失败（出口不许吃掉红）。
    """
    recorded = {}
    for status, items in (("fail", block["failures"]), ("error", block["errors"]), ("skip", block["skipped"])):
        for item in items:
            recorded.setdefault(item["case"], (status, item))
    #   这一条用例自己说"这一次判不了"（票 load/14）：它单独一格，**排在失败 / 出错 / 跳过之后**
    #   —— 一条判决只算一次，而红比"未判定"强（一个能把红吃掉的出口会让这一族永远红不起来）。
    not_judged = {}
    for item in block.get("not_judged") or []:
        not_judged.setdefault(item["case"], item)
    rows = []
    for case in block["cases"]:
        elapsed = block["case_times"].get(case)
        item = recorded.get(case)
        if item is not None:
            status, verdict = item
            detail = ("%s " % verdict["subtest"]) if verdict.get("subtest") else ""
            rows.append({"case": case, "status": status,
                         "reason": flat_reason(detail + verdict["reason"]), "elapsed": elapsed})
        elif case in not_judged:
            #   未判定：status 就是五个计数里那一个 unknown，理由整句留下（判词自己说清它是什么）。
            verdict = not_judged[case]
            detail = ("%s " % verdict["subtest"]) if verdict.get("subtest") else ""
            rows.append({"case": case, "status": "unknown",
                         "reason": flat_reason(detail + verdict["reason"]), "elapsed": elapsed})
        elif block["status"] == "foreign":
            rows.append({"case": case, "status": NOT_RUN_STATUS, "reason": "", "elapsed": None})
        elif note:
            rows.append({"case": case, "status": "unknown", "reason": note, "elapsed": None})
        else:
            rows.append({"case": case, "status": "pass", "reason": "", "elapsed": elapsed})
    return rows


def unnamed_case_id(block):
    """一块**连用例清单都没交回来**时，它的账落在哪一行上：这一块自己的令牌。

    [CASE] 行的 `case=` 那一格是个**没有空白的 token**（读它的正则按「非空白」切），所以这里给的是
    `<块名>.no-case-list`，而不是转录里那句带空格的句子（"the case list was not handed back"）——
    转录那句照旧给读散文的人看，两者说的是同一件事。
    """
    return "%s.%s" % (block.get("block") or "the-block", NO_CASE_LIST_SUFFIX)


def module_account(entry):
    """一个模块的账 —— **[CASE] 行与 [RUN] 的五个计数都只读这一份**。

    一条用例的判决只有两个来源：
      * **它自己**被记下的那条判决（失败 > 出错 > 跳过）；子测试的判决在 worker 里就并回了外层
        用例（run_all_worker.verdict_record），所以这里看到的名字一定有它自己的一行；
      * 它**跑在什么样的块 / 模块里**：块自己的结论作废（worker 崩了 / 划分漂移 / 跑错块 / 判决
        落不到用例上）记未判定，模块的结论作废（声明坏了 / 冷启超预算）整个模块记未判定，块跑的是
        异配置产物记 not-run。
    剩下的才是通过。判决**只**由这两件事决定，于是「按 [CASE] 行 grep 失败」不会漏掉 [RUN] 数出来
    的任何一条，反过来也不会多出一行（一行也不许凭空多或少 —— 这是这一层唯一的契约）。

    **连用例清单都没交回来的那一块也有它自己的一行**（票 load/03）：它一条用例名都点不出来，
    可「未被判定」这件事照样是一条要被数出来的判决 —— 以前它只进计数、没有行，于是
    `[RUN] cases=` 与五个计数对不上（cases=0 而 unknown=1），读文件的人会把账目不对称当成
    产品问题查。这一行点的是**这一块**（名字见 unnamed_case_id），理由与转录里那句同源。
    """
    void = module_void_note(entry)
    rows = []
    for block in entry["blocks"]:
        note = void or (block_note(block) if block["status"] in VOID_BLOCK_STATUSES else "")
        rows.extend(block_case_verdicts(block, note))
        if note and not block["cases"]:
            rows.append({"case": unnamed_case_id(block), "status": "unknown",
                         "reason": note, "elapsed": None})
    return {"rows": rows}


def case_rows(name, entry):
    """这个模块**逐条**用例的判决与耗时（一条一行）—— 与 [RUN] 的五个计数同源（module_account）。"""
    return [dict(row, module=name) for row in module_account(entry)["rows"]]


def perf_rows(entries, order, target):
    """超目标时长的块，一块一行（PERF 通道的第一个生产者，票 06）。

    判据只有一条：**这一块自己掐的墙钟 > 生效目标**。不给任何模块开口子 —— 崩了的、超时的、
    未判定的那几块同样按它们**真的**那笔耗时算，因为它们恰恰是最该被点名的几块；已知例外
    （单次不可再分的固定成本）也照样出这一行，理由写在块的声明里。
    """
    rows = []
    for name in order:
        entry = entries.get(name)
        if entry is None:
            continue
        for block in entry["blocks"]:
            if block["elapsed"] > target:
                rows.append({"module": block["module"], "block": block["block"],
                             "elapsed": block["elapsed"], "target": target,
                             "rc": block["rc"], "cases": len(block["cases"])})
    return rows


def perf_run_row(entries, order, jobs):
    """整趟的工作量：块的条数与它们 elapsed 的和，以及 work / jobs 那个下限（[PERF] 的第二个生产者）。

    读数只有一个来源：[BLOCK] 行自己那笔耗时（perf_rows 读的是同一批数，只是它一块一行地挑出超目标的
    那些）。这一行**不进任何判决**：不进 counts、不进退出码、不改冷启预算，与块那一行同一条提示通道。
    """
    blocks = [block for name in order for block in ((entries.get(name) or {}).get("blocks") or [])]
    work = sum(float(block["elapsed"] or 0.0) for block in blocks)
    slots = max(1, int(jobs or 1))
    return {"work": round(work, 3), "blocks": len(blocks), "floor": round(work / slots, 3)}


def module_scoreboard(entry):
    """一个模块自己的那笔账：五个计数 + 它那几块的**累计**耗时。-> dict

    计数读的是 `module_account` 那一份账 —— 与这个模块逐条 [CASE] 行**同一份**（一处账，不许两处
    各数一遍）。耗时是累计而不是一段时长：块之间是并发的，所以人读那份的 [MODULE] 行照旧不带耗时
    （那一行的形状被两个判据族按行首 / 行尾锚着）。
    """
    counts = dict((status, 0) for status in COUNTED_STATUSES)
    for row in module_account(entry)["rows"]:
        if row["status"] in counts:
            counts[row["status"]] += 1
    total = sum(float(block["elapsed"] or 0.0) for block in entry["blocks"])
    return {"pass": counts["pass"], "fail": counts["fail"], "error": counts["error"],
            "skip": counts["skip"], "unknown": counts["unknown"], "elapsed": round(total, 3)}


def record_into(recorder, entries, order, prestage, args, jobs, counts, elapsed, perf, perf_run):
    """把一次运行的结论**喂给记录器**（不渲染 —— 渲染是记录器自己的事，两份产物同源）。"""
    recorder.record_run(tier=run_label(args), jobs=jobs, elapsed=float(elapsed), cases=counts["cases"],
                        passed=counts["pass"], failed=counts["fail"], errored=counts["error"],
                        skipped=counts["skip"], unknown=counts["unknown"])
    recorder.record_perf_run(**perf_run)
    recorder.record_stage(name="package", ran=bool(prestage.get("ran")),
                          rc=prestage.get("rc"), elapsed=float(prestage.get("elapsed") or 0.0),
                          command=prestage.get("command"),
                          why=None if prestage.get("ran") else prestage.get("why"))
    for row in perf:
        recorder.record_perf(**row)
    for name in order:
        entry = entries.get(name)
        if entry is None:
            continue
        #   模块记录也带上它自己那笔账（五个计数 + 累计块耗时）：想知道「哪个模块红了几条」的人
        #   不该先 join 三千多条 case 行 —— 而那笔账与 [CASE] 行同源，所以两者不可能各说一套。
        scores = module_scoreboard(entry)
        recorder.record_module(module=name, cases=len(entry["cases"]),
                               blocks=len(entry["blocks"]),
                               window_cold_starts=entry["cold_starts"],
                               cold_start_budget=cold_start_budget(name),
                               status=entry["status"],
                               passed=scores["pass"], failed=scores["fail"],
                               errored=scores["error"], skipped=scores["skip"],
                               unknown=scores["unknown"], elapsed=scores["elapsed"])
        for block in entry["blocks"]:
            recorder.record_block(module=name, block=block["block"], pid=block["pid"], rc=block["rc"],
                                  elapsed=block["elapsed"], cases=len(block["cases"]),
                                  status=block["status"],
                                  #   「死得看得见」那四格与人读那份的 [BLOCK-DEATH] 行同源：
                                  #   两份产物都是这一个 record() 的渲染（不许两处各拼一次）。
                                  dead=block["dead"],
                                  died_on=died_on_text(block),
                                  #   两个「空」都渲染成 "-"：这一格在人读那份与机读那份里
                                  #   是**同一个值**（两处各写一遍空值的表示法一定会漂）。
                                  output=squash_lines(block["output"]) or "-",
                                  transcript=block["transcript"] or "-",
                                  #   这一块自己的现场（转录尾巴）：与人读那份挂在文件末尾的整块
                                  #   转录是同一份内容的一小截，只是它跟着机读那份走。
                                  log_tail=block["log_tail"] or "-",
                                  #   这一块自己交代的写盘失败（人读那份是 [BLOCK-SCENE] 行，
                                  #   机读那份是同一个 block 记录上的这一格 —— 同一批 record()）。
                                  scene_problems=list(block["scene_problems"]))
        for row in case_rows(name, entry):
            recorder.record_case(**row)
    return recorder


def not_run_text(entries, order, pattern, tier, counts, prestage_why, with_modules=False):
    """未跑射程那一句：桶句 + foreign build + prestage 三段，用 "; " 串起来。

    桶句来自 buckets_text()（三个使用点同源）；桶列表为空时**只有桶句消失** ——
    foreign / prestage 两段照旧（那不是射程，是缺件与前置阶段的报告）。
    「怎么跑到它们」给的是**推荐用法**那条命令（文档与判据引用的就是那几条）；
    以前这里打的是裸的 python 绝对路径 + 脚本路径：既长又与文档里的推荐用法不符
    （用户 2026-10-05 指出），但**这一句本身是契约**（快档必须自报射程 + 怎么跑到
    剩下的那部分），所以换命令、不删这一句。
    """
    parts = [buckets_text(pattern, tier, counts, with_modules=with_modules)]
    foreign = {}
    for name in order:
        entry = entries.get(name)
        if entry is None or entry["status"] != "foreign":
            continue
        for hit in entry["hits"]:
            bucket = foreign.setdefault(os.path.basename(hit), {"cases": 0, "modules": []})
            bucket["cases"] += max(1, len(entry["cases"]))
            bucket["modules"].append(name)
    if foreign:
        hits = []
        for binary in sorted(foreign):
            bucket = foreign[binary]
            hits.append("%s is not a target of this configuration => not run %s (%s); rebuild: mise run build"
                        % (binary, case_count(bucket["cases"]), ", ".join(sorted(bucket["modules"]))))
        parts.append("foreign build " + ", ".join(hits))
    else:
        parts.append("foreign build 0 cases")
    if prestage_why:
        parts.append("prestage not run (%s)" % flat_reason(prestage_why))
    return "; ".join(part for part in parts if part)


#: 头部那几格「这份读数属于谁」的**机器可读**形态：这一趟跑的时候就知道的东西，当场记下来。
#: 为什么不留给读的人事后去问：树过几天可能就不在了、exe 可能被重新建过 —— 那时再去问那棵树，
#: 问到的是**今天**的它，不是这份读数那一次的那个它（一条会撒谎的身份比没有身份更坏）。
GIT_TIMEOUT_SECONDS = 60.0


def git_answer(tree, args):
    """只读地问**那棵树自己的** git。-> (stdout, None) / (None, 为什么问不到)

    一律带 --no-optional-locks：git status 平时会顺手刷新 index（那是**写**），写入端不写那一处。
    """
    command = ["git", "--no-optional-locks", "-C", tree] + list(args)
    try:
        proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=GIT_TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, "%s: %s" % (type(exc).__name__, exc)
    if proc.returncode != 0:
        return None, "git %s exited rc=%d (%s)" % (args[0], proc.returncode,
                                                   " ".join((proc.stderr or "").split())[:120])
    return proc.stdout, None


def tree_identity_cells(tree):
    """那棵树自己的 git 报出来的三格：commit / branch / 脏不脏。

    **量不到的格子不出现**：缺一格是事实（这份读数就是没记着它），编一个值不是 —— 判据在假仓库里
    跑真的 runner 时那棵树不是 git 树，那时这几格就如实缺席，读者会说「这份文件没记 head / dirty」。

    还有一条**非问不可**的前判：git 认的那棵树必须**就是这一棵**。假仓库常常落在另一棵真 checkout
    的目录里（build/test-tmp/...），那时 git -C <假仓库> 答的是**外面那棵** —— 把它的 commit 写进
    这份读数，就是给一份别的树的读数贴上一个不属于它的身份。
    """
    top, _why = git_answer(tree, ["rev-parse", "--show-toplevel"])
    if top is None:
        return []
    if os.path.normcase(os.path.abspath(top.strip())) != os.path.normcase(os.path.abspath(tree)):
        return []
    cells = []
    for key, argv in (("head", ["rev-parse", "--short", "HEAD"]),
                      ("branch", ["rev-parse", "--abbrev-ref", "HEAD"]),
                      ("dirty", ["status", "--porcelain"])):
        answer, _why = git_answer(tree, argv)
        if answer is None:
            continue
        if key == "dirty":
            cells.append((key, "yes" if [line for line in answer.splitlines() if line.strip()] else "no"))
        elif answer.strip():
            cells.append((key, answer.strip()))
    return cells


def exe_identity_cells(exe):
    """被量的那一份 exe 是哪一份**字节**：它自己的 sha256，以及它的 mtime（文件系统报的那个时刻）。

    函数内 import 是**故意的**：整跑的判据在假仓库里跑真的 runner，而那种树里没有 tools/ ——
    那时这一格如实缺席（量不到就不写），而不是把一份实现抄进写入端（那颗 sha256 只有一处实现，
    在 tools/hashing.py）。mtime 写成纪元秒：人读那一格（exe-mtime）是给人看的本地时刻，这一格是
    给机器比的同一个时刻的另一种写法。
    """
    tools = os.path.join(ROOT, "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    cells = []
    try:
        import hashing
    except ImportError:
        hashing = None
    if hashing is not None:
        try:
            cells.append(("exe_sha256", hashing.sha256_file(exe)))
        except OSError:
            pass
    cells.append(("exe_mtime", "%d" % int(os.path.getmtime(exe))))
    return cells


def run_id_of(path):
    """这一趟的 run_id：两份孪生文件名的那个主干（与文件名逐字相同，读的人不必再去推）。"""
    return os.path.splitext(os.path.basename(path))[0]


def identity_cells(run_id, exe, stale_binary):
    """身份那几格（全是一行一个 key = value，两种孪生逐字相同）。

    run_id：这一趟是谁（与文件名同源）；checkout：哪棵树；commit / branch / 脏不脏：那棵树自己的
    git 当时说的；exe_sha256 / exe_mtime：被量的那一份 exe 的字节与时刻；cpu_count：这份读数是在
    几核的机器上跑出来的（读数自报的机器事实，不是谁去猜的）；stale_binary：那份 exe 当时是不是
    陈旧的（散文那一格 stale 照旧在，这一格只把同一件事写成机器读得出的 yes / no）。
    """
    cells = [("run_id", run_id), ("checkout", ROOT)]
    cells.extend(tree_identity_cells(ROOT))
    cells.extend(exe_identity_cells(exe))
    count = os.cpu_count()
    if count:
        cells.append(("cpu_count", "%d" % count))
    cells.append(("stale_binary", "yes" if stale_binary else "no"))
    return cells


def build_header(args, mmdm, stale_reason, jobs, actual_jobs, collected, not_run_header, prestage,
                 verdict=None, run_id=None, stale_binary=False):
    """文件头那几格（**自由键值袋**：读者按名字取，多一格只是「多了一格」）。

    `verdict` 那一格（票 load/03）说这一次整跑**产出了什么**（green / product-red / no-verdict /
    nothing-ran），它与整跑的退出码同源（run_verdict）。为什么它住在这里、不住 [RUN] 那一行：
    那一行的七个格子是两个独立读者按行首/行尾锚定的字段表（一个在测试机器这一侧、结果文件的
    另一个读者有自己的一张），往那一行加格子会让它们当场读不到这一行。
    """
    #   跑标签：pattern 覆盖时是 "pattern"，否则是档名（结果文件名 / [RUN] / [INFO] 共用）。
    header = [("tier", run_label(args))]
    #   pattern 覆盖时**紧跟其后**多一行 tier-requested：读头部的人要看得出「收集集是 pattern
    #   决定的，而建什么是按这一档」。不覆盖时那一行不出现。
    if args.pattern is not None:
        header.append(("tier-requested", args.tier))
    header += [
        ("jobs", "%d (planned concurrency %d)" % (jobs, actual_jobs)),
        ("pattern", args.pattern or DEFAULT_PATTERN),
        ("exe", mmdm),
        ("exe-mtime", fmt_time(os.path.getmtime(mmdm))),
        ("stale", stale_reason),
        ("utc", utc_stamp()),
        #   这一档的生效值，不是常量：被人用口子改过的那一次也要能看出来（值后面就写着是谁改的）。
        ("perf-target", perf_target_text(args.tier)),
        #   整跑里唯一那道防卡死的界（生效值同样回显：自检档那条反证就是把它调小）。
        ("stall-timeout", stall_timeout_text()),
        ("prestage", "ran once: %s" % prestage.get("command") if prestage.get("ran")
         else "not run (%s)" % flat_reason(prestage.get("why"))),
        ("prestage-command", prestage.get("command") or "(not run)"),
        #   **这一次整跑产出了什么**（票 load/03）：与整跑的退出码同源（run_verdict）—— 读结果文件的人
        #   不必先把五个计数加起来才知道「这一次没有人判定过」。它住在**头部**而不是 [RUN] 那一行：
        #   那一行的七个格子是两边独立读者（测试机器这一侧 + 读结果文件的那一侧）锚定的字段表，
        #   而头部按设计是自由键值袋（多一格只是多一格）—— 见 format_run_row 的注释。
        ("verdict", verdict if verdict is not None else "(not recorded)"),
        ("collected", collected),
    ]
    #   身份那几格紧跟在 utc 后面（人读那份里读起来是「这一趟是谁、在哪棵树的哪个 commit 上跑的」）。
    if run_id is not None:
        for key, value in identity_cells(run_id, mmdm, stale_binary):
            header.append((key, value))
    #   射程自报按模式分：自检档与 pattern 覆盖不报 ⇒ 那一行**不出现**（不是空值）。
    if not_run_header:
        header.append(("not-run", not_run_header))
    #   那一格是**一份声明**的 JSON（含它的人话渲染）：忽略哪些字段由它决定，读者不另编一份。
    header.append(("compare", COMPARE_CELL))
    return header


def stdout_summary(args, jobs, requested, work_items, modules, counts, elapsed, path, not_run,
                   failures, errors, unknowns, perf):
    #   夹子数的是**工作项**（块），判词也必须说工作项：块引入之后 len(items) 是块数，
    #   而这一行原来印的是 "there are only %d modules" —— 计数与判词看的是两份不同的数据。
    #   两个数都印出来（块数 / 模块数），任何一种 pattern 下都不会自相矛盾。
    #   perf=N 是 **PERF 通道的数量**（几条 [PERF] 行），明细只在结果文件里。两个变体都要带
    #   这个后缀：既有判据是子串式的，漏掉一个变体不会被它们抓到 —— 这一行由 tests/test_run_all_perf.py
    #   逐变体钉住。**不进 [RESULT]**：那一行必须与并行度逐字相同，而 PERF 的条数随负载浮动。
    verdict = run_verdict(counts)
    lines = ["[INFO] tier=%s jobs=%d pattern=%s elapsed=%.1fs perf=%d"
             % (run_label(args), jobs, args.pattern or DEFAULT_PATTERN, elapsed, perf) if jobs == requested else
             "[INFO] tier=%s jobs=%d (asked for %d, there are only %d blocks to hand out, in %d modules)"
             " pattern=%s elapsed=%.1fs perf=%d"
             % (run_label(args), jobs, requested, work_items, modules, args.pattern or DEFAULT_PATTERN, elapsed, perf),
             #   射程自报按模式分：不报的模式下**整个从句**不出现（不能留一个悬空的 "; not run "）。
             #   未判定那半句（票 load/03）：一次没人判定过的跑与一次「判定为否」在**码**上和
             #   这一行上都不许长得一样。「一次 fail 都没有」时说的是这一跑根本没产出判定；
             #   有 fail / error 时那几条未判定照旧要说清它们不是被判为否。
             "[RESULT] passed %d, failed %d, errored %d, skipped %d, unknown %d (per-item reasons are in the result file)%s%s"
             % (counts["pass"], counts["fail"], counts["error"], counts["skip"], counts["unknown"],
                "; not run " + not_run if not_run else "",
                ("; this run produced no verdict: %d case(s) were never judged, and not one case was"
                 " judged as a failure (a case nobody judged is not a case that was judged no)"
                 % counts["unknown"]) if verdict == RUN_VERDICT_NO_VERDICT else
                ("; %d case(s) were never judged (they are undetermined, not judged no)"
                 % counts["unknown"]) if counts["unknown"] else ""),
             "[FILE] %s (full result: one line per case [CASE] (stable prefix + verdict + elapsed), per-module [MODULE], "
             "per-block [BLOCK] (the elapsed of a module is no longer one number: its blocks run in parallel), "
             "whole-run [RUN], prestage [STAGE], and the tracebacks plus the per-item skip reasons (with the paths that were searched and the fetch-back command), "
             "sorted by module name)" % path,
             "[FILE] %s (machine readable: produced by the same recorder as the one above, one record per line; "
             "the three questions -- slowest cases / failures and skips / per-block elapsed -- are answered by reading it directly)" % jsonl_path(path)]
    for case, reason in failures:
        lines.append("[FAIL] %s: %s" % (case, reason))
    for case, reason in errors:
        lines.append("[ERROR] %s: %s" % (case, reason))
    for case, note in unknowns:
        lines.append("[UNKNOWN] %s: %s" % (case, note))
    return lines
