#!/usr/bin/env python
#MISE description="计时读数入口：默认构建开发版，跑一次 bench 并留下人读/机读两份读数（--no-build 与 --mmdm 是逃生口）"
"""bench 入口：默认构建开发版，跑一次 bench 并留下人读/机读两份读数。

--no-build 不构建；--mmdm 自己给二进制并隐含 --no-build；构建参数一律点名拒绝；其余参数原样交给 runner。

退出码：0 绿 / 1 pinned CPython 不在或不符 / 2 构建失败 / 6 参数被点名拒绝 /
        10 机器前提量不出来（拒绝跑，什么都没量） / 11 待测项没交回读数 /
        12 待测项身份缺失或不符（那条读数标 invalid） / 13 登记表坏了 / 14 runner 自己的参数拒绝。
        10..14 由 runner 原样转交。
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import pinned_python  # noqa: E402

ENV_BUILD_DIR = "MMDM_BUILD_DIR"
DEFAULT_BUILD_DIR = "build"
RUNNER = os.path.join("benchmarks", "run_bench.py")

EXE_NAME = "mmdm.exe" if os.name == "nt" else "mmdm"


TASK_FLAGS = ("--no-build",)
RUNNER_FLAGS_WITH_VALUE = ("--mmdm", "--results", "--label", "--pattern", "--cpu")
RUNNER_FLAGS = ("--list",)
HELP_FLAGS = ("-h", "--help", "/?")

#: 从 runner 原样转交，这里不另定一套。
PASSTHROUGH_EXIT_CODES = tuple(range(10, 15))

BUILD_HINT = "mise run build -- -DNAME=VALUE"
RUNNER_FLAG_LIST = ("--mmdm EXE  --results DIR  --label TEXT  --pattern GLOB  --cpu N  --list")

EXIT_OK = 0
EXIT_NO_PYTHON = 1
EXIT_BUILD_FAILED = 2
EXIT_BAD_ARGUMENTS = 6
#: runner 崩在自己那一段之外时也没有任何读数，与条目没交回读数同类。
EXIT_ITEM_VOID = 11

USAGE = """usage: mise run bench [task argument]... [runner argument]...
   task arguments (this script consumes them; they never reach the runner):
     --no-build            build nothing at all and measure the exe already on disk
   runner arguments (the whole line goes to benchmarks/run_bench.py):
     --mmdm EXE            the binary being measured; its sha256 is one premise in the file header
                           (**implies --no-build** and says so when it fires)
     --results DIR         where the two result files land (default <repo>/build/bench-results)
     --label TEXT          the label in the result file name (default bench)
     --pattern GLOB        run only the matching items, named by item, module, module file or
                           module:name (the same narrowing the test entry has); a glob that matches
                           nothing is refused by name instead of running as an empty pass
     --cpu N               the one core this run is pinned to (default 0): the runner pins itself
                           and every item child inherits it, so one run's readings do not wander
                           between a fast core and a slow one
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
    # stdout 重定向到文件/管道时是块缓冲，自报行必须当场 flush，否则挤到子进程输出之后。
    print("[INFO] " + message, flush=True)


def env_build_dir():
    return os.environ.get(ENV_BUILD_DIR) or os.path.join(ROOT, DEFAULT_BUILD_DIR)


def refuse_unknown(token):

    if token.startswith(("-D", "--D", "/D")):
        return ["%s is a build argument: this task decides *whether* to build, it never takes"
                " configure arguments" % token,
                "  build with it:  " + BUILD_HINT]
    return ["%r is not an argument of mise run bench" % token,
            "  task arguments:   " + ", ".join(TASK_FLAGS),
            "  runner arguments: " + RUNNER_FLAG_LIST,
            "  build arguments:   " + BUILD_HINT]


def parse_arguments(argv):
    """-> (kind, payload)；kind ∈ {help, runner, refuse}，refuse 的 payload 是判词行。"""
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
    """-> (自报行, 要 mise run 的任务名列表)。"""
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
    """只走那一个构建入口，不在这里重做 configure。"""
    return subprocess.run(["mise", "run", name], cwd=ROOT).returncode


def main(argv):
    # pin 检查必须在参数解析之前。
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
    # 参数必须在构建之前判完，否则缺值的 --mmdm 会先付一份几分钟的构建才被拒。
    notes, plan = build_plan(task_flags, runner_args)
    for line in notes:
        info(line)
    for task in plan:
        rc = run_mise_task(task)
        if rc != 0:
            fail("mise run %s: build failed (rc=%d), the bench run was not started" % (task, rc))
            return EXIT_BUILD_FAILED

    # --list 只收集、不量任何东西，所以不替它填 --mmdm；两者都给仍由 runner 点名拒绝。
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
