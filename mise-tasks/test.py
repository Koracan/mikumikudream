#!/usr/bin/env python
#MISE description="Run test"
"""Build what the chosen tier needs and run the tests.

--tier fast / self-test build the dev variant; --tier full also builds the portable variant;
--no-build skips both; --mmdm implies --no-build.

Exit codes: 0 green; 1 not green (product-red or no-verdict); 2 could not run
(bad argument, pin failure, build failure, refusal, prestage failure).
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
TESTS = os.path.join(ROOT, "tests")
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

from tools.runtime import pinned_python  # noqa: E402
from run_all_collect import EXIT_CANNOT_RUN, EXIT_NOT_GREEN, EXIT_OK  # noqa: E402

ENV_BUILD_DIR = "MMDM_BUILD_DIR"
ENV_PACK_EXE_DIR = "MMDM_PACK_EXE_DIR"
DEFAULT_PACK_EXE_DIR = "build/portable-build"

EXE_NAME = "mmdm.exe" if os.name == "nt" else "mmdm"

#: 本入口自己消费、不交给 runner 的参数。
TASK_FLAGS = ("--no-build",)
RUNNER_FLAGS_WITH_VALUE = ("--tier", "--jobs", "-j", "--pattern", "--mmdm", "--mmdm_gui")
RUNNER_FLAGS = ("--verbose", "--list")
HELP_FLAGS = ("-h", "--help")
TIERS = ("fast", "full", "self-test")
FAST_TIER = "fast"
FULL_TIER = "full"
SELF_TEST_TIER = "self-test"

BUILD_HINT = "mise run build -- -DNAME=VALUE"
RUNNER_FLAG_LIST = ("--tier fast|full|self-test  --jobs N  -j N  --pattern GLOB  --mmdm EXE"
                    "  --mmdm_gui EXE  --verbose  --list")

USAGE = """usage: mise run test [--no-build] [runner argument]...
  task arguments (consumed here; never reach the runner):
    --no-build            build nothing and test the exe already on disk
  runner arguments (handed to tests/run_all.py):
    --tier fast|full|self-test
                          fast (default) = tests/modules;
                          full = tests/modules + tests/full, and also builds the portable variant
                          the real-archive acceptance packs;
                          self-test = tests/self
    --jobs N / -j N       concurrent worker processes (default min(cpu_count, 12)); -j 1 is serial
    --pattern GLOB        one filename glob matched across tests/modules, tests/full and
                          tests/self (a name without a suffix gets .py filled in); ignores --tier
    --mmdm EXE            the exe under test; implies --no-build
    --mmdm_gui EXE        the window executable the modules that open a real window start, handed
                          to them as $MMDM_GUI_EXE (default build/mmdm_gui.exe when present)
    --verbose             also print each module's verbosity=2 transcript on stdout
    --list                list the collected cases and exit
  -h / --help             this text
  build arguments are refused by name; build with: %s
  no arguments = build the dev variant, then run the fast tier
  exit codes: 0 green; 1 not green (product-red or no-verdict); 2 could not run
              (bad argument, pin failure, build failure, refusal, prestage failure)""" % BUILD_HINT


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def info(message):
    # stdout 重定向到文件/管道时是块缓冲，自报行必须当场 flush，否则挤到子进程输出之后。
    print("[INFO] " + message, flush=True)


def env_build_dir():
    return os.environ.get(ENV_BUILD_DIR) or os.path.join(ROOT, "build")


def pack_exe_dir():
    return os.environ.get(ENV_PACK_EXE_DIR) or DEFAULT_PACK_EXE_DIR


def refuse_unknown(token):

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
                return "refuse", ["%s takes a value: this task's runner arguments %s are split into"
                                  ' two tokens ("--flag value")'
                                  % (token, " / ".join(RUNNER_FLAGS_WITH_VALUE))]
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


def build_plan(task_flags, runner_args):
    """-> (自报行, 要 mise run 的任务名列表)。"""
    own_exe = flag_value(runner_args, "--mmdm")
    tier = flag_value(runner_args, "--tier") or FAST_TIER
    if own_exe is not None:
        return ["--mmdm %s: you gave your own exe, so this run builds nothing (--no-build"
                " implied)" % own_exe], []
    if "--no-build" in task_flags:
        return ["--no-build: no configure, no build; the tests run on the exe already on disk"], []
    if tier == FULL_TIER:
        return ["tier full: the full tier measures build/%s and packs the real archive from the"
                " portable variant, so this run builds both" % EXE_NAME,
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
    """只走那一个构建入口，不在这里重做 configure。"""
    return subprocess.run(["mise", "run", name], cwd=ROOT).returncode


#: 收尾那一段印几行：身份 + 计数 + 最多这几条 note（有界，判词不丢）。
VERDICT_NOTE_LINES = 4
#: runner 收尾自己报写下哪份读数的那一行。
FILE_LINE = "[FILE] "


def write_through(chunk):
    """按字节原样转出去：转录里有中文，重编码只会坏事。"""
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is None:
        sys.stdout.write(chunk.decode("utf-8", "replace"))
        sys.stdout.flush()
        return
    buffer.write(chunk)
    buffer.flush()


def run_the_runner(python, runner_args):
    """跑整跑，逐行原样转出输出，并交回它报过的 [FILE] 路径；-u 保住长跑时实时可见。"""
    proc = subprocess.Popen([python, "-u", os.path.join(ROOT, "tests", "run_all.py"), *runner_args],
                            cwd=ROOT, stdout=subprocess.PIPE)
    reported = []
    for raw in iter(proc.stdout.readline, b""):
        write_through(raw)
        line = raw.decode("utf-8", "replace")
        if line.startswith(FILE_LINE):
            reported.append(line[len(FILE_LINE):].split(" (")[0].strip())
    return proc.wait(), reported


def print_verdict(reported):
    """把 runner 报的那一份 JSONL 读数交给读数机器念一遍；不改退出码。"""
    if not reported:
        # runner 没报读数就没有可念的；这不是「没判定」，退出码已经说了是哪一种形状。
        return
    # 取最后一行：--verbose 的转录里可能夹着嵌套整跑报的 [FILE]，那不是这一跑的读数。
    path = reported[-1]
    try:
        from tools.readings import test_readings
    except ImportError as exc:
        print("[INFO] the reading of this run is at %s, and the readings machine (tools/readings/test_readings.py)"
              " is not in this tree, so there is no verdict to print here (%s)" % (path, exc), flush=True)
        return
    try:
        lines = test_readings.verdict_lines(test_readings.load_run(path), VERDICT_NOTE_LINES)
    except Exception as exc:  # noqa: BLE001
        print("[INFO] the reading at %s could not be read back (%s: %s)"
              % (path, type(exc).__name__, exc), flush=True)
        return
    print("[INFO] verdict of this run, read back from %s:" % path, flush=True)
    for line in lines:
        print(line, flush=True)

def main(argv):
    python, rc = pinned_python.check(exit_missing=EXIT_CANNOT_RUN,
                                    exit_no_checker=EXIT_CANNOT_RUN,
                                    exit_pin=EXIT_CANNOT_RUN)
    if rc != EXIT_OK:
        return rc

    kind, payload = parse_arguments(argv)
    if kind == "help":
        print(USAGE)
        return EXIT_OK
    if kind == "refuse":
        for line in payload:
            fail(line)
        return EXIT_CANNOT_RUN

    task_flags, runner_args = payload
    tier = flag_value(runner_args, "--tier") or FAST_TIER
    if tier.lower() not in TIERS:
        for line in refuse_tier(tier):
            fail(line)
        return EXIT_CANNOT_RUN

    notes, plan = build_plan(task_flags, runner_args)
    for line in notes:
        info(line)
    for task in plan:
        rc = run_mise_task(task)
        if rc != 0:
            fail("mise run %s: build failed (rc=%d), tests were not run" % (task, rc))
            return EXIT_CANNOT_RUN

    if flag_index(runner_args, "--mmdm") < 0:
        runner_args = ["--mmdm", os.path.join(os.path.abspath(env_build_dir()), EXE_NAME)] \
            + runner_args
    info("run tests")
    rc, reported = run_the_runner(python, runner_args)
    print_verdict(reported)
    if rc == EXIT_OK:
        print("[OK] tests", flush=True)
        return EXIT_OK
    if rc == EXIT_CANNOT_RUN:
        fail("the run could not run (the runner's exit is 2)")
        return EXIT_CANNOT_RUN
    fail("tests not green (the runner's exit is %d)" % rc)
    return EXIT_NOT_GREEN


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
