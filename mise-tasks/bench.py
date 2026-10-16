#!/usr/bin/env python
#MISE description="计时读数入口：默认构建开发版，跑一次 bench 并留下人读/机读两份读数（--no-build 与 --mmdm 是逃生口）"
"""bench 的入口：与 `mise run test` 同形，跑一次 bench 并**必然留下读数**（ADR-0037）。

bench **不挂进** fast / full / self-test 任何一档：跑它由人显式发起，所以它不会在一个「跑一切」的
命令里被无意带上。它自己的机器面判据住在 `mise run test --tier self-test` 的
tests/test_run_all_bench_*.py 里（与 tests/test_tools_mise_test.py 判本入口同一条形状）。

这个入口只做四件事：**判参数**（在任何东西被构建之前）、**建开发版**（除非 --no-build / --mmdm）、
把剩下的参数原样交给 bench runner（benchmarks/run_bench.py）、把 runner 的退出码转交出去。
它自己不跑任何待测项、不自己拼任何读数。

## 与 `mise run test` 同形的那几条

    * 无参数                ->  mise run build（开发版），然后跑 bench
    * --no-build            ->  一次 configure 都不跑（在盘上那一份上忠实量）
    * --mmdm <exe>          ->  **隐含 --no-build**（"我自己那一份"与"替你构建"是矛盾的），并自己报一行
    * 构建参数一律点名拒绝   ->  -DNAME=VALUE / --DNAME=VALUE / /DNAME=VALUE 是 *mise run build* 的
                               参数（mise 会吃掉 `--`，所以 `mise run bench -- -DNAME=VALUE` 落到
                               入口的 argv 上是同一条拒绝）
    * 陈旧二进制的守卫       ->  runner 自己的职责，照旧生效（bench 量的是哪一份二进制必须点得出来）

## 退出码（** bench 自己那一段**，与测试入口的 0..6 不是一套语义）

        0  绿：收齐了，每一条待测项都有一条有效读数
        1  pinned CPython 不在 / pin 不符 / pin 校验器不在（与测试入口同一件事，同一个码）
        2  构建失败（与测试入口同一件事，同一个码）
        6  参数被点名拒绝（构建参数、不认识的名字、flag 缺值 —— 与测试入口同一族判词）
       10  a machine premise is missing（某一格前提**量不出来** ⇒ **拒绝跑**：什么都不量、不进读数、
           不写结果文件；判词点名那一格、该给什么）
       11  a benchmark item handed back no reading（崩了 / 超时 / 答案里没有 duration_ms）
       12  an item's identity is missing or disagrees with its declaration（逐字命令行 / 哪一份
           预览 / 世界从哪一帧起）⇒ 那条读数标 invalid 并带上为什么，同跑其余照出
       13  the declaration registry is broken（一条都没收到 / 名字重了 / 有标记没声明 / 有声明没标记）
       14  the bench runner's own argument refusal

    10..14 由 runner 原样转交（那一份表的唯一实现在 benchmarks/run_bench.py 的 BENCH_EXIT_SEGMENT），
    所以「前提缺」与「条目没读数」与「登记表坏了」在两条命令行上是同一个码、同一句判词。

**拒绝跑发生在 runner 里**：前提那一格的唯一实现是 benchmarks/premises.py，而「被量二进制」那一格
在构建之前根本不存在 —— 所以不带 --no-build 的 mise run bench 会**先付一次构建**再被拒。这是有意的：
入口不抄第二份前提判定（两处各判一次一定会漂），而这一跑什么也没量、也没写结果文件。

## 结果落在哪儿

    人读一份、机读一份，同源（同一个记录器）：
        build/bench-results/<UTC>-<label>.txt
        build/bench-results/<UTC>-<label>.jsonl
    跑完把它贴进回报 —— 一次 bench 跑只留**一份**读数，不往一个文件里追加。
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import pinned_python  # noqa: E402 —— 「解释器在盘上且是 pin 认的系列」只有一份实现

ENV_BUILD_DIR = "MMDM_BUILD_DIR"
DEFAULT_BUILD_DIR = "build"
RUNNER = os.path.join("benchmarks", "run_bench.py")

EXE_NAME = "mmdm.exe" if os.name == "nt" else "mmdm"

#: 本入口自己消费、不交给 runner 的参数（与 mise-tasks/test.py 的 TASK_FLAGS 同族）。
TASK_FLAGS = ("--no-build",)
RUNNER_FLAGS_WITH_VALUE = ("--mmdm", "--results", "--label")
RUNNER_FLAGS = ("--list",)
HELP_FLAGS = ("-h", "--help", "/?")

#: 这一段**从 runner 转交**，不在这里抄一份（两份各自会漂；入口只负责原样放行）。
PASSTHROUGH_EXIT_CODES = tuple(range(10, 15))

BUILD_HINT = "mise run build -- -DNAME=VALUE"
RUNNER_FLAG_LIST = ("--mmdm EXE  --results DIR  --label TEXT  --list")

EXIT_OK = 0
EXIT_NO_PYTHON = 1
EXIT_BUILD_FAILED = 2
EXIT_BAD_ARGUMENTS = 6
#: runner 自己崩了（回来的码不在 10..14 那段里）⇒ 没有任何一条读数，与「一条待测项没交回读数」
#: 同一件事：那个码是从 runner 的 BENCH_EXIT_SEGMENT 转交过来的，不是这里另定的一套。
EXIT_ITEM_VOID = 11

USAGE = """usage: mise run bench [task argument]... [runner argument]...
   task arguments (this script consumes them; they never reach the runner):
     --no-build            build nothing at all and measure the exe already on disk
   runner arguments (the whole line goes to benchmarks/run_bench.py):
     --mmdm EXE            the binary being measured; its sha256 is one premise in the file header
                           (**implies --no-build** and says so when it fires)
     --results DIR         where the two result files land (default <repo>/build/bench-results)
     --label TEXT          the label in the result file name (default bench)
     --list                list the collected benchmark items and exit (nothing runs)
   build arguments are refused by name -- this task decides *whether* to build, it never takes
   configure arguments (mise strips the `--` separator, so `mise run bench -- -DNAME=VALUE`
   lands on exactly the same refusal):
     %s
   exit codes: 0 green / 1 the pinned CPython is missing or of the wrong series / 2 build failed /
     6 arguments refused by name / 10..14 the bench segment (a missing machine premise / an item
     that handed back no reading / an item whose identity is missing or disagrees with its
     declaration / the declaration registry / the runner's own argument refusal)
   no argument = build + one bench run; -h|--help|/? = this text""" % BUILD_HINT


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def info(message):
    #   显式 flush：stdout 被重定向到文件/管道时 Python 是块缓冲，不 flush 的话这些自报行会
    #   整块挤到子进程输出之后 —— 「建了什么 / 为什么这次不建」必须**当场**看得见。
    print("[INFO] " + message, flush=True)


def env_build_dir():
    return os.environ.get(ENV_BUILD_DIR) or os.path.join(ROOT, DEFAULT_BUILD_DIR)


def refuse_unknown(token):
    """不认识的 token 的判词行。构建参数与别的名字分开说（旧习惯一定会照样粘过来）。"""
    if token.startswith(("-D", "--D", "/D")):
        return ["%s is a build argument: this task decides *whether* to build, it never takes"
                " configure arguments" % token,
                "  build with it:  " + BUILD_HINT]
    return ["%r is not an argument of mise run bench" % token,
            "  task arguments:   " + ", ".join(TASK_FLAGS),
            "  runner arguments: " + RUNNER_FLAG_LIST,
            "  build arguments:   " + BUILD_HINT]


def parse_arguments(argv):
    """-> (kind, payload)：kind ∈ {help, runner, refuse}；refuse 的 payload 是判词行。"""
    task_flags = []
    runner_args = []
    index = 0
    while index < len(argv):
        token = argv[index]
        lowered = token.lower()
        if lowered in HELP_FLAGS:
            return "help", None
        if lowered in TASK_FLAGS:
            task_flags.append(lowered)
            index += 1
            continue
        if lowered in RUNNER_FLAGS_WITH_VALUE:
            if index + 1 >= len(argv):
                return "refuse", ["%s takes a value: this task's runner arguments --mmdm /"
                                  " --results / --label are split into two tokens"
                                  ' ("--flag value")' % token]
            runner_args.extend(argv[index:index + 2])
            index += 2
            continue
        if lowered in RUNNER_FLAGS:
            runner_args.append(token)
            index += 1
            continue
        return "refuse", refuse_unknown(token)
    return "runner", (task_flags, runner_args)


def flag_index(args, flag):
    for index, token in enumerate(args):
        if token.lower() == flag:
            return index
    return -1


def flag_value(args, flag):
    index = flag_index(args, flag)
    return args[index + 1] if index >= 0 else None


def build_plan(task_flags, runner_args):
    """这一份表就是本入口的编排。-> (自报行, 要 mise run 的任务名列表)。"""
    own_exe = flag_value(runner_args, "--mmdm")
    if own_exe is not None:
        return ["--mmdm %s: you gave your own exe, so this run builds nothing (--no-build"
                " implied)" % own_exe,
                "  the runner's stale guard still applies to that exe: the header records the"
                " sha256 of exactly the binary that was measured"], []
    if "--no-build" in task_flags:
        return ["--no-build: no configure, no build; the readings measure the exe already on disk",
                "  the runner's stale guard still applies (what was measured has to be named)"], []
    return ["mise run build (dev -> %s)" % os.path.abspath(env_build_dir()),
            "  the bench runner measures that dev variant and records its sha256"], ["build"]


def run_mise_task(name):
    """走**那一个**构建入口（mise-tasks/build.py），不在这里重做一份 configure。"""
    return subprocess.run(["mise", "run", name], cwd=ROOT).returncode


def main(argv):
    # pin 先于参数解析：这一条任务要跑的每一样东西都用那个解释器，解释器不对就没有「先跑 --help」。
    python, rc = pinned_python.check(exit_missing=EXIT_NO_PYTHON,
                                    exit_no_checker=EXIT_NO_PYTHON,
                                    exit_pin=EXIT_NO_PYTHON)
    if rc != EXIT_OK:
        return rc

    kind, payload = parse_arguments(argv)
    if kind == "help":
        print(USAGE)
        return EXIT_OK
    if kind == "refuse":
        for line in payload:
            fail(line)
        return EXIT_BAD_ARGUMENTS

    task_flags, runner_args = payload
    #   全部参数都在**任何东西被构建之前**判完：否则一次手滑的 --mmdm 后面漏一个值，要先付一份
    #   几分钟的构建，才轮到 argparse 顶回来。
    notes, plan = build_plan(task_flags, runner_args)
    for line in notes:
        info(line)
    for task in plan:
        rc = run_mise_task(task)
        if rc != 0:
            fail("mise run %s: build failed (rc=%d), the bench run was not started" % (task, rc))
            return EXIT_BUILD_FAILED

    #   --list 是「只收集、只报告」：什么都不量，所以这一入口**不**替它填被量的那一份二进制
    #   （填了就是「点名一个没被量的东西」）。--mmdm 与 --list 一起显式给仍然被 runner 点名拒绝。
    if flag_index(runner_args, "--mmdm") < 0 and "--list" not in [token.lower()
                                                                          for token in runner_args]:
        runner_args = ["--mmdm", os.path.join(os.path.abspath(env_build_dir()), EXE_NAME)] \
            + runner_args
    info("run bench")
    rc = subprocess.run([python, os.path.join(ROOT, RUNNER), *runner_args],
                        cwd=ROOT).returncode
    if rc == EXIT_OK:
        print("[OK] bench", flush=True)
        return EXIT_OK
    if rc in PASSTHROUGH_EXIT_CODES:
        fail("bench failed (exit %d: the bench segment; see the [FAIL] lines above)" % rc)
        return rc
    fail("bench did not come back cleanly (exit %d): the runner exited outside its own bench"
         " segment, so there is no reading at all" % rc)
    return EXIT_ITEM_VOID


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
