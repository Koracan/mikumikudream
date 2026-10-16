#!/usr/bin/env python
#MISE description="按档构建 + 跑测试：快档与自检档只建开发版；--tier full 在它之后加一份便携版；--no-build 一次 configure 都不跑（--mmdm 隐含它）"
"""构建 + 跑整跑。唯一的测试缝是 CLI：tests/run_all.py 收集 tests/test_*.py。

这个入口只认 **runner 参数**；构建参数一条也不接（它们属于 `mise run build -- -DNAME=VALUE`）。
先构建、再把参数交给 runner，所以**参数必须全部在建之前判完** —— 否则一次手滑的 `--tier 写错`
要先付一份几分钟的构建，才轮到 argparse 顶回来。

按什么建什么（这一份表是本入口唯一的编排声明）：
    * 无参数 / --tier fast  ->  mise run build                （开发版 -> build/mmdm.exe）
    * --tier full           ->  mise run build 之后 mise run portable-build
        全量档里 110+ 个模块测的是 build/mmdm.exe，而打包前置阶段喂的是便携那份：**两份都要**。
        只建便携那份，全量档要么被陈旧守卫当场拒，要么在别人刚建的 exe 上跑。
    * --tier self-test      ->  mise run build                （开发版 -> build/mmdm.exe）
        自检档的判据测的是**仓库里非产品的那一半**（测试机器 + 读数机器），没有一条消费便携包：只建开发版那一份。
    * --no-build            ->  一次 configure 都不跑；在盘上那份上忠实测
    * --mmdm <exe>          ->  隐含 --no-build（"我自己那份"与"替你构建"是矛盾的），并自己报一行

`--no-build` 与 `--allow-stale-binary` 正交：前者不构建、守卫照旧；后者连守卫也放行。
`--no-build --allow-stale-binary` = 就测盘上这一个 exe。

退出码（**本入口自己的编号空间**，与 runner 那一套不是同一张表）：0 绿 /
        1 pinned CPython 不在 / 2 构建失败 / 3 **测出产品红**（外加 runner 的拒跑 rc=2）/
        4 pin 不符 / 5 pin 校验器不在 / 6 参数被点名拒绝（构建参数、不认识的名字、档位取值不合法、
        默认 pattern、flag 缺值）/ **7 这一次没有判定**（runner 自己那个码，见 run_all_collect
        那张 RUN_EXIT_* 表 —— 那一份是唯一的实现，两边不漂由判据钉住）：有未判定而没有 fail / error、
        问不到构建图、打包前置阶段失败短路，三条同形同码，都进这一格。
        3 仍然是「测出产品红」：runner 的拒绝（守卫 rc=2）今天也记 3，那是既有形状、本票不动它；
        而「没人判定过」要自己的一个码（7），否则读码的人分不出「判定为否」与「没人判定过」。
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
TESTS = os.path.join(ROOT, "tests")
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

import pinned_python  # noqa: E402 —— 「解释器在盘上且是 pin 认的系列」只有一份实现
#   整跑的码表只有一份实现（tests/run_all_collect.py 的 RUN_EXIT_*）：这一入口读它，不在这里
#   再写一遍 3 / 2 这些数 —— 两边各写一份一定会漂，而漂的正是「没人判定过」与「判定为否」。
from run_all_collect import RUN_EXIT_NO_VERDICT as RUNNER_NO_VERDICT_RC  # noqa: E402
#   pattern 的归一化与默认 pattern 的判词都住在 tests/run_all_collect.py（**唯一一份**：
#   runner 侧的 tests/run_all.py 读的就是它）。这一入口要在**建之前**判出「你写的这个串归一化
#   之后就是默认 pattern」，所以它也得读同一份实现，而不是在这里再写一份「补 .py」。
from run_all_collect import default_pattern_verdict, normalize_pattern  # noqa: E402

ENV_BUILD_DIR = "MMDM_BUILD_DIR"
ENV_PACK_EXE_DIR = "MMDM_PACK_EXE_DIR"
DEFAULT_PACK_EXE_DIR = "build/portable-build"

EXE_NAME = "mmdm.exe" if os.name == "nt" else "mmdm"

#: 本入口自己消费、不交给 runner 的参数。
TASK_FLAGS = ("--no-build",)
RUNNER_FLAGS_WITH_VALUE = ("--tier", "--jobs", "-j", "--pattern", "--mmdm")
RUNNER_FLAGS = ("--verbose", "--allow-stale-binary", "--list")
HELP_FLAGS = ("-h", "--help", "/?")
TIERS = ("fast", "full", "self-test")
FAST_TIER = "fast"
FULL_TIER = "full"
SELF_TEST_TIER = "self-test"

#: 显式写出默认那个 pattern 串会在建之前被拒：那等于一条隐蔽的「跑一切」，而收集集由档位决定。
#: 判的是**归一化之后**的串（补 .py 的唯一实现在 tests/run_all_collect.normalize_pattern），所以
#: 写 --pattern test_* 也落在这条判词上；两侧的判词文案同样只有一份（default_pattern_verdict）。
#: 另一处默认在 tests/run_all.py 的 argparse（--pattern 的 default）；这条判据由 runner 那一半
#: （tests/test_run_all_tiers.py 的 pattern 覆盖判据）钉住两边不漂 —— 改一处必须改另一处。
DEFAULT_PATTERN = "test_*.py"

EXIT_OK = 0
EXIT_NO_PYTHON = 1
EXIT_BUILD_FAILED = 2
EXIT_TESTS_FAILED = 3
EXIT_PIN_FAILED = 4
EXIT_NO_PIN_CHECKER = 5
EXIT_BAD_ARGUMENTS = 6
#: 这一次**没有判定**（票 load/03）：runner 给它自己的一个码（RUNNER_NO_VERDICT_RC），这一入口
#: 把它映射到自己这一层的 7 —— 3 仍然是「测出产品红」，两件事不许共用一个码（本入口的 3 还兼着
#: 「runner 拒跑 rc=2」那条既有形状）。
EXIT_NO_VERDICT = 7

BUILD_HINT = "mise run build -- -DNAME=VALUE"
RUNNER_FLAG_LIST = ("--tier fast|full|self-test  --jobs N  -j N  --pattern GLOB  --mmdm EXE"
                    "  --verbose  --allow-stale-binary  --list")

USAGE = """usage: mise run test [task argument]... [runner argument]...
  task arguments (this script consumes them; they never reach the runner):
    --no-build            build nothing at all and test the exe already on disk
                          (the runner's stale guard still applies -- only --allow-stale-binary
                          lets a stale one through)
  runner arguments (the whole line goes to tests/run_all.py):
    --tier fast|full|self-test
                          fast (default) = the fast tier; full = the full tier (release /
                          wrap-up), which also builds the portable variant that the packaging
                          pre-stage consumes; self-test = the criteria that judge the repository's
                          non-product half (the test machine + the readings machine), dev variant only
    --jobs N / -j N       worker processes
    --pattern GLOB        run only the matching cases (a segment without a suffix gets .py filled
                          in, and | unions several globs; without it the tier decides)
    --mmdm EXE            the exe under test; **implies --no-build** and says so when it fires
    --verbose             transcribe each module's verbosity to stdout
    --allow-stale-binary  run even a stale exe (orthogonal to --no-build)
    --list                list the collected modules and exit
  build arguments are refused by name -- this task decides *whether* to build, it never takes
  configure arguments (mise strips the `--` separator, so `mise run test -- -DNAME=VALUE`
  lands on exactly the same refusal):
    %s
  no argument = build + the fast tier; -h|--help|/? = this text""" % BUILD_HINT


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def info(message):
    # 显式 flush：stdout 被重定向到文件/管道时 Python 是块缓冲，不 flush 的话这些自报行会
    # 整块挤到子进程输出之后 —— 「建了什么 / 为什么这次不建」必须**当场**看得见。
    print("[INFO] " + message, flush=True)


def env_build_dir():
    return os.environ.get(ENV_BUILD_DIR) or os.path.join(ROOT, "build")


def pack_exe_dir():
    return os.environ.get(ENV_PACK_EXE_DIR) or DEFAULT_PACK_EXE_DIR


def refuse_unknown(token):
    """不认识的 token 的判词行。构建参数与别的名字分开说（旧习惯一定会照样粘过来）。"""
    if token.startswith(("-D", "--D", "/D")):
        return ["%s is a build argument: this task decides *whether* to build, it never takes"
                " configure arguments" % token,
                "  build with it:  " + BUILD_HINT]
    return ["%r is not an argument of mise run test" % token,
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
                return "refuse", ["%s takes a value: this task's runner arguments --tier / --jobs"
                                  " / -j / --pattern / --mmdm are split into two tokens"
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


def refuse_tier(value):
    return ["--tier %s is not a tier: pick %s" % (value, " or ".join(TIERS)),
            "  the tier is checked here, before anything is built"]


def refuse_default_pattern(value):
    """默认 pattern 的判词行（文案的**唯一实现**在 tests/run_all_collect.py，两侧入口读同一份）。

    判的是**归一化之后**的那一个：--pattern test_*.py 与 --pattern test_* 是同一个串（后者少了
    后缀），两个都要拒、都要点名，判词还得说清后者为什么等于默认 pattern。
    """
    return default_pattern_verdict(value, normalize_pattern(value), "before anything is built")


def build_plan(task_flags, runner_args):
    """这一份表就是本入口的编排。-> (自报行, 要 mise run 的任务名列表)。"""
    own_exe = flag_value(runner_args, "--mmdm")
    tier = flag_value(runner_args, "--tier") or FAST_TIER
    if own_exe is not None:
        return ["--mmdm %s: you gave your own exe, so this run builds nothing (--no-build"
                " implied)" % own_exe,
                "  the runner's stale guard and its cross-config ruling still apply to that exe"
                " (only --allow-stale-binary lets a stale one through)"], []
    if "--no-build" in task_flags:
        return ["--no-build: no configure, no build; the tests run on the exe already on disk",
                "  the runner's stale guard still applies (only --allow-stale-binary lets a"
                " stale one through)"], []
    if tier == FULL_TIER:
        return ["tier full: the full tier measures build/%s and its packaging pre-stage consumes"
                " the portable variant, so this run builds both" % EXE_NAME,
                "  mise run build           (dev      -> %s)" % os.path.abspath(env_build_dir()),
                "  mise run portable-build  (portable -> %s)"
                % os.path.abspath(pack_exe_dir())], ["build", "portable-build"]
    if tier == SELF_TEST_TIER:
        return ["tier %s: mise run build (dev -> %s)" % (tier, os.path.abspath(env_build_dir())),
                "  the %s tier's criteria judge the repository's non-product half (the test machine"
                " + the readings machine); not one of them consumes the package, so nothing else is"
                " built" % tier], ["build"]
    return ["tier %s: mise run build (dev -> %s)" % (tier, os.path.abspath(env_build_dir())),
            "  the %s tier measures build/%s and consumes no package, so nothing else is built"
            % (tier, EXE_NAME)], ["build"]


def run_mise_task(name):
    """走**那一个**构建入口（mise-tasks/build.py），不在这里重做一份 configure。"""
    return subprocess.run(["mise", "run", name], cwd=ROOT).returncode


def main(argv):
    # pin 先于参数解析：这一条任务要跑的每一样东西都用那个解释器，解释器不对就没有「先跑 --help」。
    python, rc = pinned_python.check(exit_missing=EXIT_NO_PYTHON,
                                    exit_no_checker=EXIT_NO_PIN_CHECKER,
                                    exit_pin=EXIT_PIN_FAILED)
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
    tier = flag_value(runner_args, "--tier") or FAST_TIER
    if tier.lower() not in TIERS:
        for line in refuse_tier(tier):
            fail(line)
        return EXIT_BAD_ARGUMENTS

    #   归一化之后判（补 .py 的实现只有一份：tests/run_all_collect.normalize_pattern）；
    #   原始串照原样交给 runner —— 归一化是 runner 收集时那一步的事，这一入口不替它改写参数。
    pattern = flag_value(runner_args, "--pattern")
    if pattern is not None and normalize_pattern(pattern) == DEFAULT_PATTERN:
        for line in refuse_default_pattern(pattern):
            fail(line)
        return EXIT_BAD_ARGUMENTS

    notes, plan = build_plan(task_flags, runner_args)
    for line in notes:
        info(line)
    for task in plan:
        rc = run_mise_task(task)
        if rc != 0:
            fail("mise run %s: build failed (rc=%d), tests were not run" % (task, rc))
            return EXIT_BUILD_FAILED

    if flag_index(runner_args, "--mmdm") < 0:
        runner_args = ["--mmdm", os.path.join(os.path.abspath(env_build_dir()), EXE_NAME)] \
            + runner_args
    info("run tests")
    rc = subprocess.run([python, os.path.join(ROOT, "tests", "run_all.py"), *runner_args],
                        cwd=ROOT).returncode
    if rc == RUNNER_NO_VERDICT_RC:
        #   「没产出判定」有自己的码（票 load/03）：读码的人不必读完结果文件才知道这一次没人判定过。
        fail("this run produced no verdict (the runner's own exit %d; its product-red one is 1 and a"
             " refusal is 2): nothing here was judged, so this is not 'the tests failed'" % rc)
        return EXIT_NO_VERDICT
    if rc != 0:
        fail("tests failed (exit %d)" % rc)
        return EXIT_TESTS_FAILED
    print("[OK] tests", flush=True)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
