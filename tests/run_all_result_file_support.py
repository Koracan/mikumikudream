#!/usr/bin/env python3
"""结果文件那一族判据的**夹具**：读那几行（[CASE] / [MODULE] / [BLOCK] / [BLOCK-DEATH] / 文件头那几格）、
算某一棵假仓库里那一块的落点、造一棵**真的** git 树、以及那两条注入臂。

这些函数**不是判据** —— 判定住在用它们的两个模块里：读数文件那一半在 tests/test_run_all_result_file.py，
"这一趟跑自己的形状与身份"那一半在 tests/test_run_all_result_file_header.py。拆出来的理由只有一条：
合在一起装不进源文件 1500 行的上限；而"读那几行 / 造那棵树"本来就不是判据（与 gui_entries_support.py /
readings_report_support.py 那一族同形：文件名不是 test_*.py，于是不进收集）。

夹具是**这里造**的吗？不：假仓库本身仍旧由 tests/run_all_harness.py 的 make_repo 造（那一份实现只有
一个）；这一份只是那一族判据自己读它、改它、给它铺 git 树的那几只手的唯一一份。

这一份不读时钟（本仓口径）。
"""
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
if os.path.join(ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tools"))

import run_all            # noqa: E402 —— 落点与那一份账的名字从它那唯一一处实现里取
import run_all_harness as harness  # noqa: E402 —— 陈旧那个前件要 harness.OLD
import tmp_root           # noqa: E402 —— 那个 scratch 根的唯一实现（票 load/02 的落点判据读它）


FAILING = '''import unittest


class FailingProbeTest(unittest.TestCase):
    def test_case_0(self):
        self.fail("deliberately red: this case is supposed to fail")

    def test_case_1(self):
        self.assertTrue(True)
'''


#: 文件头**必须**有的那几格。`verdict` 是票 load/03 加的那一格：这一次整跑**产出了什么**
#: （green / product-red / no-verdict / nothing-ran）—— 它住在头部而不是 [RUN] 那一行，因为那一行的
#: 七个格子是两个独立读者（tests/run_all_harness.py 与 tools/test_readings.py）锚定的字段表。
#   身份与机器事实那几格（写入端在**写的时候**就知道它们）：一份读数于是自带身份 —— 树过几天可能
#   就不在了、exe 可能被重新建过，那时再去问那棵树，问到的是今天的它。
#   还有几格（head / branch / dirty / exe_sha256）**只在量得到时才在**：git 认的那棵树必须就是这一棵
#   （假仓库常常落在另一棵真 checkout 里），而那颗 sha256 只有一处实现（tests/ 这一族要被整族复制进
#   假仓库，那种树里没有 tools/）。它们的判据自己把前提开出来（见 TheHeaderRecords... 那一族）。
HEADER_KEYS = ("tier", "jobs", "pattern", "exe", "exe-mtime", "stale", "utc", "verdict",
               "run_id", "checkout", "exe_mtime", "cpu_count", "stale_binary")

#: 文件头**不许**有的那一格（票 load/04）：跑一趟档位不必先回答「这台机器当时忙不忙」。
#: 负载声明整个退场 —— 结果文件头不再要求人声明任何东西（那件事属于测量，不属于判定）。
HEADER_KEYS_NOBODY_HANDS_IN = ("load",)


#: 一条 [CASE] 行的形状：稳定前缀 + 模块 + 用例名 + 判决 + 耗时（+ 可选的第一条理由）。
CASE_ROW = re.compile(r"^\[CASE\] module=(?P<module>\S+) case=(?P<case>\S+) status=(?P<status>\S+) "
                      r"elapsed=(?P<elapsed>\S*)(?: reason=(?P<reason>.*))?$")
#: 一条 [MODULE] 行的形状：模块 + 条数 + **块数** + 窗口冷启次数与预算。
#: 它**没有** elapsed：块并发之后「模块耗时」不再是一个时长（max？span？求和？都没有意义），
#: 耗时归到每块那一行。
MODULE_ROW = re.compile(r"^\[MODULE\] module=(?P<module>\S+) cases=(?P<cases>\d+) "
                        r"blocks=(?P<blocks>\d+) window_cold_starts=(?P<cold>\d+) "
                        r"window_cold_start_budget=(?P<budget>\S+)$")


#: 一条 [BLOCK] 行的形状：模块 / 块名 / pid / rc / 耗时 / 用例数。**取代**今天的 [WORKER] 行。
BLOCK_ROW = re.compile(r"^\[BLOCK\] module=(?P<module>\S+) block=(?P<block>\S+) pid=(?P<pid>\S+) "
                       r"rc=(?P<rc>\S+) elapsed=(?P<elapsed>\S+) cases=(?P<cases>\d+)$")
#: 一条 [BLOCK-DEATH] 行的形状（票 load/02）：块非零退出 / 被杀 / 丢了清单时，紧跟它自己的
#: [BLOCK] 行多出来的一行。output= 那一格是**单行化**的尾部 —— 所以这里的 output= 是 greedy 的，
#: 按**最后**一个 " transcript=" 切：捕获到的输出里正好写了那一串时这一行也不会被切错。
DEATH_ROW = re.compile(r"^\[BLOCK-DEATH\] module=(?P<module>\S+) block=(?P<block>\S+) rc=(?P<rc>\S+) "
                       r"died_on=(?P<died_on>\S+) output=(?P<output>.*) transcript=(?P<transcript>.*)$")


def case_rows(body):
    """结果文件里那几行 [CASE]（形状不对的那一行照样给出来，让判据能点名它长什么样）。"""
    rows = []
    for line in body.splitlines():
        if not line.startswith("[CASE] "):
            continue
        match = CASE_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def module_rows(body):
    rows = []
    for line in body.splitlines():
        if not line.startswith("[MODULE] "):
            continue
        match = MODULE_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def block_rows(body):
    """结果文件里那几行 [BLOCK]（形状不对的那一行照样给出来，让判据能点名它长什么样）。"""
    rows = []
    for line in body.splitlines():
        if not line.startswith("[BLOCK] "):
            continue
        match = BLOCK_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def scratch_root_for(repo):
    """一棵假仓库的 scratch 根：那个根的名字取自**唯一那处实现**（tests/tmp_root.py）。

    「测试临时文件的根叫什么、在哪儿」只有一个实现，判据②不许把它再拼一遍（自己拼一份就是第二处
    实现 —— 自检档那条纪律判的正是这件事）。假仓库里那份 runner 是逐字复制过去的，所以按名字把它
    搬到那棵树上就是对的。
    """
    return os.path.join(repo, "build", os.path.basename(tmp_root.TEST_TMP))


def scene_landing_for(repo, module, index=1):
    """某一棵假仓库里这个模块那一块的**落点**：(目录, 现场 JSON, 转录文本)。

    判据要**先**在那个落点上放一个持有者 / 占位物再跑那一趟，所以它得自己算得出那个路径；
    路径的名字从 run_all 那唯一一处实现里取（basename），不在判据里再拼一遍（自检档那条纪律）。
    """
    scene, transcript = run_all.block_scene_paths(index, module, run_all.WHOLE_MODULE_BLOCK)
    directory = os.path.join(scratch_root_for(repo), os.path.basename(run_all.scene_dir()))
    os.makedirs(directory, exist_ok=True)
    return (directory,
            os.path.join(directory, os.path.basename(scene)),
            os.path.join(directory, os.path.basename(transcript)))


def death_rows(body):
    """结果文件里那几行 [BLOCK-DEATH]（形状不对的那一行照样给出来，让判据能点名它长什么样）。"""
    rows = []
    for line in body.splitlines():
        if not line.startswith("[BLOCK-DEATH] "):
            continue
        match = DEATH_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def death_row_of(body, module):
    """某个模块那一行 [BLOCK-DEATH]（一个模块一块的夹具里就是恰好一行）。"""
    return [row for row in death_rows(body) if row.get("module") == module]


def case_row_problems(rows, expected_total):
    """「一条用例一行、带稳定前缀、带耗时」那条判定。**反证就是从这里抽掉一个字段。**

    它同时覆盖三件事，缺一条都红：行数 == 收集到的条数（一条用例恰好一行，不多不少）、
    每行能被那个正则整个解析（稳定前缀）、耗时那一格在。`elapsed=unknown` 也算「在」——
    worker 崩了就是没有真耗时，编一个数才是错的（那正是今天缺的东西）。
    """
    problems = []
    if len(rows) != expected_total:
        problems.append("the file holds %d [CASE] lines while %d cases were collected (a case needs exactly one line)"
                        % (len(rows), expected_total))
    for row in rows:
        if "raw" in row:
            problems.append("this line is not shaped like [CASE] module=... case=... status=... elapsed=...: %s" % row["raw"])
            continue
        if not row.get("elapsed"):
            problems.append("%s / %s: the elapsed field is empty" % (row["module"], row["case"]))
    return problems


def records_of(proc):
    path = run_all.jsonl_path(harness.result_path(proc))
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle.read().splitlines()]


def consumer_modules():
    return {name + ".py": 'import unittest\n\n\nclass P(unittest.TestCase):\n'
                           '    def test_p(self):\n        self.assertTrue(True)\n'
            for name in run_all.PACKAGE_STAGE_CONSUMERS}


#: 块里的用例在运行时把 worker 干掉：这一块的用例**一条都没被判**。
#: 它们自己的那一行不许说「通过」（那是漏读的另一种形态），理由也要在行上。
CRASHING_CASE = '''import os
import unittest


class CrashProbeTest(unittest.TestCase):
    def test_case_0(self):
        self.assertTrue(True)

    def test_case_1(self):
        os._exit(3)
'''


def header_keys(body):
    '''结果文件头部那一格的键（判「某一格在不在」用它，不拿正则啃散文）。'''
    keys = []
    for line in body.split("[RESULT-BEGIN]", 1)[0].splitlines():
        if " = " in line:
            keys.append(line.split(" = ", 1)[0].strip())
    return keys


def header_verdict(body):
    """这一次整跑**产出了什么**：头部那一格 verdict 的值（没有就问文件头要）。"""
    for line in body.split("[RESULT-BEGIN]", 1)[0].splitlines():
        if line.startswith("verdict = "):
            return line.split(" = ", 1)[1].strip()
    return ""


def header_cell_problems(body):
    '''文件头那几格：该在的在，**不许**有人手写的那一格。-> [判词]

    两个方向都判：少一格 = 读的人拿不到那件事；多一格 `load = …` = 跑一趟档位又要人回答
    「这台机器当时忙不忙」（负载声明退场，票 load/04）。
    '''
    keys = header_keys(body)
    problems = []
    for key in HEADER_KEYS:
        if key not in keys:
            problems.append("the file header carries no %s cell" % key)
    for key in HEADER_KEYS_NOBODY_HANDS_IN:
        if key in keys:
            problems.append("the file header still carries a hand-written %s cell: a tier run must not"
                            " ask anyone whether this machine was busy" % key)
    return problems


#: 判据造一棵真的 git 树时提交者用谁（与 tests/test_readings_report.py 那份夹具同一个理由：
#: 两棵内容相同的树 + 同一秒的提交 = 同一个对象，而「两棵树报出两个 commit」要判得动）。
FAKE_GIT_COMMITTER = ("-c", "user.email=fixture@example.invalid", "-c", "user.name=fixture",
                      "-c", "commit.gpgsign=false")


def make_the_exe_older_than_the_sources(repo):
    """把这份 exe 弄成**陈旧**的（比构建它的源旧）：这是那一道守卫的前件，判据自己按构造开出来。"""
    exe = os.path.join(repo, "build", "mmdm.exe")
    os.utime(exe, (harness.OLD - 600.0, harness.OLD - 600.0))
    return exe


def run_git(repo, *args):
    """判据自己算期望值时用的 git（不经过被测实现）。"""
    proc = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    assert proc.returncode == 0, "the fixture own git could not run (%s): %s" % (args, proc.stderr)
    return proc.stdout


def cells_of(body):
    """文件头那一袋键 -> 值（**不**归一化：判的就是写下来那几个字节）。"""
    cells = {}
    for line in body.split("[RESULT-BEGIN]", 1)[0].splitlines():
        if " = " in line:
            key, value = line.split(" = ", 1)
            cells[key.strip()] = value
    return cells


def prepare_a_tree_that_can_be_asked(repo, dirty=False):
    """给假仓库一棵**真的** git 树 + 那一份唯一的 sha256 实现。-> {"head": …, "branch": …}

    两样都是写入端量那几格时真的要用到的东西：一棵 git 树（`git -C <repo>` 认的必须是**这一棵**，
    不是外面那一棵 —— 假仓库常常落在另一棵真 checkout 的目录里），以及 tools/hashing.py（假仓库里
    本来没有 tools/，而写入端不许抄第二份实现）。所以这条判据自己把前提开出来。
    """
    os.makedirs(os.path.join(repo, "tools"), exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, "tools", "hashing.py"), os.path.join(repo, "tools", "hashing.py"))
    with open(os.path.join(repo, "marker.txt"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("a tracked file, so this tree has something to be dirty about\n")
    #   这一趟自己写下的东西（结果文件、那个 scratch 根、解释器的 __pycache__）不算「脏」：真仓的
    #   忽略表里就是这几样，而一个假仓库里没它，一次跑就会让「干净的那条臂」永远读到 yes
    #   （那判的就不是这件事了）。判据只抄**它需要的那几行**，不抄整张表：多一行就说明这里判的是
    #   别的东西。
    with open(os.path.join(repo, ".gitignore"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("build/\n__pycache__/\n")
    run_git(repo, "init", "-q")
    run_git(repo, "add", "-A")
    run_git(repo, *FAKE_GIT_COMMITTER, "commit", "-q", "-m", "the fixture commit")
    if dirty:
        with open(os.path.join(repo, "marker.txt"), "a", encoding="utf-8", newline="\n") as handle:
            handle.write("an uncommitted line\n")
    return {"head": run_git(repo, "rev-parse", "--short", "HEAD").strip(),
            "branch": run_git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()}


#: 反证臂：块记录那一格现场尾巴不再读那块自己的转录。
BLOCK_TAIL_FIXED = (
    '                                  log_tail=block["log_tail"] or "-",',
    '                                  log_tail="-",   # 反证臂：这一格不再读现场')

