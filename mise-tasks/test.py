#!/usr/bin/env python
#MISE description="按档构建 + 跑测试：快档与自检档只建开发版；--tier full 在它之后加一份便携版；--no-build 一次 configure 都不跑（--mmdm 隐含它）"
"""按档构建并跑整跑：只接 runner 参数，构建参数一条也不接；参数全部在建之前判完。

--tier fast / self-test 只建开发版；--tier full 额外建便携版；--no-build 不 configure；
--mmdm 隐含 --no-build；--allow-stale-binary 连陈旧守卫也放行。

退出码：0 绿 / 1 pinned CPython 不在 / 2 构建失败 / 3 测出产品红（runner 拒跑也记这个码）/
        4 pin 不符 / 5 pin 校验器不在 / 6 参数被点名拒绝 / 7 这一次没有判定（有未判定而无 fail、
        问不到构建图、打包前置失败短路，三条同码）。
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

import pinned_python  # noqa: E402
# 整跑的码表只有一份实现，这里读它，不在这里重数 3 / 2。
from run_all_collect import RUN_EXIT_NO_VERDICT as RUNNER_NO_VERDICT_RC  # noqa: E402
# 结果目录的名字也从写入端那一份取。
from run_all_collect import RESULTS_DIRNAME as RUN_RESULTS_DIRNAME  # noqa: E402
# 默认 pattern 的判词与归一化也读同一份实现：要在建之前判出来。
from run_all_collect import default_pattern_verdict, normalize_pattern  # noqa: E402

ENV_BUILD_DIR = "MMDM_BUILD_DIR"
ENV_PACK_EXE_DIR = "MMDM_PACK_EXE_DIR"
DEFAULT_PACK_EXE_DIR = "build/portable-build"

EXE_NAME = "mmdm.exe" if os.name == "nt" else "mmdm"

#: 本入口自己消费、不交给 runner 的参数。
TASK_FLAGS = ("--no-build",)
RUNNER_FLAGS_WITH_VALUE = ("--tier", "--jobs", "-j", "--pattern", "--mmdm", "--mmdm_gui")
RUNNER_FLAGS = ("--verbose", "--allow-stale-binary", "--list")
HELP_FLAGS = ("-h", "--help", "/?")
TIERS = ("fast", "full", "self-test")
FAST_TIER = "fast"
FULL_TIER = "full"
SELF_TEST_TIER = "self-test"

#: 显式写出默认 pattern 会在建之前被拒：那等于一条隐蔽的「跑一切」；判的是归一化之后的串。
DEFAULT_PATTERN = "test_*.py"

EXIT_OK = 0
EXIT_NO_PYTHON = 1
EXIT_BUILD_FAILED = 2
EXIT_TESTS_FAILED = 3
EXIT_PIN_FAILED = 4
EXIT_NO_PIN_CHECKER = 5
EXIT_BAD_ARGUMENTS = 6
#: 没有判定时 runner 给自己的码，这里映射成 7；3 仍是测出产品红，两件事不共用一个码。
EXIT_NO_VERDICT = 7

BUILD_HINT = "mise run build -- -DNAME=VALUE"
RUNNER_FLAG_LIST = ("--tier fast|full|self-test  --jobs N  -j N  --pattern GLOB  --mmdm EXE"
                    "  --mmdm_gui EXE  --verbose  --allow-stale-binary  --list")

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
    --mmdm_gui EXE        the window executable the modules that open a real window start
                          (default build/mmdm_gui.exe, the product one; only those modules are redirected)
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
    """默认 pattern 的判词行，文案从判词实现读；判的是归一化之后的串。"""
    return default_pattern_verdict(value, normalize_pattern(value), "before anything is built")


def build_plan(task_flags, runner_args):
    """-> (自报行, 要 mise run 的任务名列表)。"""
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
    """只走那一个构建入口，不在这里重做 configure。"""
    return subprocess.run(["mise", "run", name], cwd=ROOT).returncode


#: 收尾那一段印几行：身份 + 计数 + 最多这几条 note（有界，判词不丢）。
VERDICT_NOTE_LINES = 4
#: 一趟读数 = 人读 + 同名机读一对。
READING_TWIN_SUFFIXES = ("txt", "jsonl")
#: runner 收尾自己报写下哪份读数的那一行（人读那份在前），这一入口从它认这一跑。
FILE_LINE = "[FILE] "


def readings_dir():
    """这一次跑读数的落点：被跑的那棵树的结果目录（名字取自写入端那一份实现）。"""
    return os.path.join(ROOT, RUN_RESULTS_DIRNAME)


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


def reading_names():
    """结果目录里的读数 -> {主干: [文件名…]}（一份读数 = 一对孪生，所以按主干算一份）。"""
    try:
        names = os.listdir(readings_dir())
    except OSError:
        return {}
    readings = {}
    for name in names:
        stem, ext = os.path.splitext(name)
        if ext.lower().lstrip(".") in READING_TWIN_SUFFIXES:
            readings.setdefault(stem, []).append(name)
    return readings


def readings_carrying(test_readings, run_id):
    """-> 自己记着这个 run_id 的读数 [(主干, [文件名…])]，按主干排序；只读每份开头一小段。"""
    found = []
    for stem, names in sorted(reading_names().items()):
        halves = [os.path.join(readings_dir(), "%s.%s" % (stem, ext)) for ext in READING_TWIN_SUFFIXES]
        path = next((half for half in halves if os.path.isfile(half)), None)
        if path is None:
            continue
        try:
            said = test_readings.reading_id(path)
        except Exception:  # noqa: BLE001
            said = None
        if said == run_id:
            found.append((stem, sorted(names)))
    return found


def print_verdict(reported):
    """把 runner 报的那一份读数交给读数机器念一遍；零份或多份都如实说，不猜，也不改退出码。"""
    paths = [path for path in reported
             if os.path.splitext(path)[1].lower().lstrip(".") in READING_TWIN_SUFFIXES]
    if not paths:
        # runner 没报读数就没有可念的；这不是「没判定」，退出码已经说了是哪一种形状。
        return
    # 取最后一行：--verbose 的转录里可能夹着嵌套整跑报的 [FILE]，那不是这一跑的读数。
    run_id = os.path.splitext(os.path.basename(paths[-1]))[0]
    try:
        import test_readings
    except ImportError as exc:
        print("[INFO] the reading of this run is at %s, and the readings machine (tools/test_readings.py)"
              " is not in this tree, so there is no verdict to print here (%s)" % (paths[-1], exc), flush=True)
        return
    found = readings_carrying(test_readings, run_id)
    if len(found) != 1:
        print("[INFO] no verdict printed: %d reading(s) in %s carry the run id of this run (%s)%s -- the"
              " verdict below is skipped rather than guessing which one this run wrote"
              % (len(found), readings_dir(), run_id,
                 (": " + ", ".join(stem for stem, _names in found)) if found else ""), flush=True)
        return
    stem, names = found[0]
    path = os.path.join(readings_dir(), next((name for name in names if name.endswith(".txt")), names[0]))
    try:
        lines = test_readings.verdict_lines(test_readings.load_run(path), VERDICT_NOTE_LINES)
    except Exception as exc:  # noqa: BLE001
        print("[INFO] the reading at %s could not be read back (%s: %s)"
              % (path, type(exc).__name__, exc), flush=True)
        return
    # 身份那一行以 #run_id 开头，与 readings 入口印的逐字相同。
    print("[INFO] verdict of this run, read back from %s:" % path, flush=True)
    for line in lines:
        print(line, flush=True)

def main(argv):
    # pin 检查必须在参数解析之前。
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

    # 归一化之后判，但原始串原样交给 runner；这一入口不替它改写参数。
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
    rc, reported = run_the_runner(python, runner_args)
    # 收尾只在这里一处：读数机器念完这一跑的读数，才轮到本入口的码。
    print_verdict(reported)
    if rc == RUNNER_NO_VERDICT_RC:
        # 「没产出判定」有自己的码：读码的人不必读完结果文件就知道。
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
