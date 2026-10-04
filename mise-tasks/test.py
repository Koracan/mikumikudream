#!/usr/bin/env python
#MISE description="构建 + 跑测试：先建便携版（否则整跑前置阶段没有包可交、消费它的模块只能 skip），再快档"
#MISE depends=["portable-build"]
"""构建 + 跑整跑。唯一的测试缝是 CLI：tests/run_all.py 收集 tests/test_*.py。

参数分流（一条规则，实现只有下面这一份）：runner 参数与 build 参数**不混在一行里**。
    * 只有 runner 参数（--tier V / --jobs N / -j N / --pattern V / --mmdm V / --verbose /
      --allow-stale-binary / --list）⇒ 整行交给 tests\run_all.py，构建不带参数；
    * 没有 runner 参数 ⇒ 整行原样交给构建（-D... 就走这条路），runner 跑默认档；
    * 两类混在一行 ⇒ [FAIL] + 退出码 6，并点名该分开跑的两条命令。
这条规则在 cmd 里必须靠「原样透传」才成立（cmd 在 = 处分词，-DNAME=VALUE 到不了 cmake）；
这里 sys.argv 本来就是分好词的，规则与传参方式无关。

退出码：0 绿 / 1 pinned CPython 不在 / 2 构建失败 / 3 测试失败 / 4 pin 不符 /
        5 pin 校验器不在 / 6 参数分流里有问题（混用、flag 缺值）。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import pinned_python  # noqa: E402 —— 「解释器在盘上且是 pin 认的系列」只有一份实现

ENV_BUILD_DIR = "MMDM_BUILD_DIR"

RUNNER_FLAGS_WITH_VALUE = ("--tier", "--jobs", "-j", "--pattern", "--mmdm")
RUNNER_FLAGS = ("--verbose", "--allow-stale-binary", "--list")
HELP_FLAGS = ("-h", "--help", "/?")

EXIT_OK = 0
EXIT_NO_PYTHON = 1
EXIT_BUILD_FAILED = 2
EXIT_TESTS_FAILED = 3
EXIT_PIN_FAILED = 4
EXIT_NO_PIN_CHECKER = 5
EXIT_BAD_ARGUMENTS = 6

USAGE = """usage: mise run test [runner argument]...
  runner arguments (go to tests/run_all.py): --tier fast|full  --jobs N|-j N  --pattern GLOB  --mmdm EXE  --verbose  --allow-stale-binary  --list
    the whole line goes to the runner and the build runs with no arguments
  build arguments (go to the cmake configure line): -DNAME=VALUE ...
    with runner arguments: the whole line goes to the build untouched, the runner runs at its default tier
  the two kinds are never mixed in one command line; no argument = build + fast tier; --tier full = the full tier (release / wrap-up); -h|--help|/? = this text"""


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def env_build_dir():
    return os.environ.get(ENV_BUILD_DIR) or os.path.join(ROOT, "build")


def split_arguments(argv):
    """-> (kind, payload)：kind ∈ {runner, build, help, mixed, missing_value}。"""
    saw_runner = saw_build = False
    index = 0
    while index < len(argv):
        lowered = argv[index].lower()
        if lowered in HELP_FLAGS:
            return "help", None
        if lowered in RUNNER_FLAGS_WITH_VALUE:
            saw_runner = True
            if index + 1 >= len(argv):
                return "missing_value", argv[index]
            index += 2
            continue
        if lowered in RUNNER_FLAGS:
            saw_runner = True
            index += 1
            continue
        saw_build = True
        index += 1
    if saw_runner and saw_build:
        return "mixed", argv
    return ("runner" if saw_runner else "build"), argv


def build(args):
    """走**那一个**构建入口，不在这里重做一份 configure。"""
    argv = ["mise", "run", "build"]
    if args:
        argv.append("--")
        argv.extend(args)
    return subprocess.run(argv, cwd=ROOT).returncode


def main(argv):
    # pin 先于参数分流：这一条任务要跑的每一样东西都用那个解释器，解释器不对就没有「先跑 --help」。
    python, rc = pinned_python.check(exit_missing=EXIT_NO_PYTHON,
                                    exit_no_checker=EXIT_NO_PIN_CHECKER,
                                    exit_pin=EXIT_PIN_FAILED)
    if rc != EXIT_OK:
        return rc

    kind, payload = split_arguments(argv)
    if kind == "help":
        print(USAGE)
        return EXIT_OK
    if kind == "missing_value":
        fail('%s takes a value: the runner arguments --tier / --jobs / -j / --pattern / --mmdm are '
             'split into two tokens ("--flag value")' % payload)
        return EXIT_BAD_ARGUMENTS
    if kind == "mixed":
        fail("runner arguments and build arguments in one command line; they go to two different "
             "steps and mixing them hides which one failed -- run them separately")
        fail("  build first:  mise run build -- -DNAME=VALUE")
        fail("  tests after:  mise run test --tier full")
        return EXIT_BAD_ARGUMENTS

    build_args = [] if kind == "runner" else payload
    runner_args = payload if kind == "runner" else []

    rc = build(build_args)
    if rc != 0:
        fail("build failed (rc=%d), tests were not run" % rc)
        return EXIT_BUILD_FAILED

    print("[INFO] run tests")
    exe = os.path.join(os.path.abspath(env_build_dir()), "mmdm.exe" if os.name == "nt" else "mmdm")
    rc = subprocess.run([python, os.path.join(ROOT, "tests", "run_all.py"), "--mmdm", exe,
                         *runner_args], cwd=ROOT).returncode
    if rc != 0:
        fail("tests failed (exit %d)" % rc)
        return EXIT_TESTS_FAILED
    print("[OK] tests")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
