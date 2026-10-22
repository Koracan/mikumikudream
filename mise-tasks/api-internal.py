#!/usr/bin/env python
#MISE description="内部算子清单（缺省读窗口程序 mmdm_gui.exe 的 --api-json）：渲染到 stdout，不打包也能读到与包里那份同一份"
"""为什么缺省读的是窗口那个程序：包里那份文档就是从它的 --api-json 渲染的
（tools/pack_portable.py 的 api_exit 读的就是包里那个 MikuMikuDream.exe）。两条出口的算子表并不相同
（界面层那几条只在窗口程序里），所以拿命令行那份渲染出来的清单会比包里那份少一截 —— 那正是这条命令
要防的漂移。--exe / $MMDM_EXE 可以点名别的程序，没有静默回退：缺省那个不在 / 起不来就具名拒绝，
绝不退回命令行那份。

它要的 Qt 环境复用 mise-tasks/gui_screenshot.py 的那一份解析（qt_root() 与 <qt>/bin 进 PATH），
这里不写第二份。--api-json 在 QApplication 之前就返回（src/gui/main.cpp 里 main 那一支），
所以这条命令不起窗口、很便宜。

stdout 只有那份文档；stderr 一行 [INFO] program=<那个程序的绝对路径>，判据读它就知道这一趟读的是谁。

退出码：0 绿 / 2 缺省那个程序不在 / 3 Qt 不在（含显式给的根是坏的；候选与取回命令由 qt_root() 印出来）/
        4 那个程序起不来或输出不是 JSON / 5 渲染拒绝（出口缺某一格等，点名那一条）。
"""
import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, HERE)

import api_doc_internal  # noqa: E402 —— 那份文档的渲染与判据（形状只有那一份）
import gui_screenshot  # noqa: E402 —— Qt 根的那一份解析（这里只借它，不写第二份）
import portable_common as common  # noqa: E402 —— 窗口那个程序在构建目录里的名字

ENV_EXE = "MMDM_EXE"
ENV_BUILD = "MMDM_BUILD"
BUILD_DIR = "build"

EXIT_OK = 0
EXIT_NO_PROGRAM = 2
EXIT_NO_QT = 3
EXIT_PROGRAM_BROKEN = 4
EXIT_RENDER_REFUSED = 5

INFO_PREFIX = "[INFO] "


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def write_stdout(text):
    """把那一串字节原样写到 stdout：文档的行尾是接口的一部分（恒 LF），文本层会把 LF 翻成 CRLF。"""
    sys.stdout.buffer.write(text.encode("utf-8"))
    sys.stdout.buffer.flush()


def default_program(environ=None):
    """缺省读的那个程序：$MMDM_EXE，否则 <build>/mmdm_gui.exe（窗口那个，包里那份文档的来源）。

    environ 给定则按给定那一份读（判据用它算期望值，不必改进程环境）。
    """
    values = os.environ if environ is None else environ
    named = values.get(ENV_EXE)
    if named:
        return named
    build = values.get(ENV_BUILD) or os.path.join(ROOT, BUILD_DIR)
    if not os.path.isabs(build):
        build = os.path.join(ROOT, build)
    return os.path.join(build, common.GUI_BUILD_NAME)


def the_command_line(program):
    """怎么启动那个程序：批处理替身（.cmd / .bat）要经 cmd 跑，并用 /d 关掉它的 AutoRun。

    为什么关 AutoRun：那一条（本机的 cmd 里是切代码页）会把一行横幅混进出口，而出口的字节是要被
    json 解析的。真的程序是 PE，不走这一支。
    """
    if os.path.splitext(program)[1].lower() in (".cmd", ".bat"):
        return [os.environ.get("COMSPEC") or "cmd.exe", "/d", "/c", program, "--api-json"]
    return [program, "--api-json"]


def read_the_exit(program, qt_bin):
    """跑一次 <program> --api-json -> (payload 或 None, 退出码)。

    在一个临时目录里跑（读一次出口就是真跑一次那个程序）；Qt 的 bin 目录进 PATH（那个程序链着它，
    而开发版的构建目录里没有那些 DLL）。起不来或输出不是 JSON -> 具名拒绝。
    """
    work = tempfile.mkdtemp(prefix="api-internal-")
    env = dict(os.environ)
    env["PATH"] = os.path.abspath(qt_bin) + os.pathsep + env.get("PATH", "")
    try:
        try:
            proc = subprocess.run(the_command_line(program), cwd=work, env=env,
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace")
        except OSError as exc:
            fail("%s will not start: %s" % (program, exc))
            fail("  it needs its Qt DLLs beside it or on PATH: %s" % os.path.join(qt_bin, "*"))
            fail("  build it with: mise run build (a verified Qt: mise run fetch_qt, then set %s)"
                 % gui_screenshot.ENV_QT_ROOT)
            return None, EXIT_PROGRAM_BROKEN
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if proc.returncode != 0:
        blob = ((proc.stdout or "") + (proc.stderr or "")).strip().replace(chr(10), " | ")
        fail("%s --api-json will not run (rc=%d): %s" % (program, proc.returncode, blob[:400]))
        fail("  if it cannot load a Qt DLL, put the Qt bin directory on PATH: %s"
             % os.path.abspath(qt_bin))
        return None, EXIT_PROGRAM_BROKEN
    try:
        return json.loads(proc.stdout), EXIT_OK
    except ValueError as exc:
        fail("the output of %s --api-json is not JSON: %s" % (program, exc))
        return None, EXIT_PROGRAM_BROKEN


def main(argv):
    parser = argparse.ArgumentParser(description="render the internal operator list of one program")
    parser.add_argument("--exe", default=None,
                        help="the program whose --api-json is rendered (default: $%s, then"
                             " <build>/%s -- the window program the package's document comes from)"
                             % (ENV_EXE, common.GUI_BUILD_NAME))
    parser.add_argument("--payload", default=None,
                        help="render a payload saved as JSON instead of running a program (the same"
                             " payload renders the same bytes)")
    parser.add_argument("--print-payload", action="store_true",
                        help="print the payload this run read instead of the document (judged by the"
                             " criteria: the program's own answer, not a copy)")
    args = parser.parse_args(argv)
    if args.payload:
        print(INFO_PREFIX + "payload=" + os.path.abspath(args.payload), file=sys.stderr)
        try:
            with io.open(args.payload, encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError) as exc:
            fail("cannot read the payload %s: %s" % (args.payload, exc))
            return EXIT_PROGRAM_BROKEN
    else:
        program = os.path.abspath(args.exe or default_program())
        if not os.path.isfile(program):
            fail("the program is not there: %s" % program)
            fail("  it is the one whose --api-json the document comes from (a window program):"
                 " %s" % common.GUI_BUILD_NAME)
            fail("  build it with: mise run build (a verified Qt: mise run fetch_qt, then set %s)"
                 % gui_screenshot.ENV_QT_ROOT)
            fail("  or name another program with --exe / %s (there is no fallback: a list rendered"
                 " from another front end would be a different list)" % ENV_EXE)
            return EXIT_NO_PROGRAM
        root, rc = gui_screenshot.qt_root()
        if root is None:
            return EXIT_NO_QT
        print(INFO_PREFIX + "program=" + program, file=sys.stderr)
        payload, rc = read_the_exit(program, os.path.join(root, "bin"))
        if payload is None:
            return rc
    if args.print_payload:
        write_stdout(json.dumps(payload, ensure_ascii=False, indent=1) + chr(10))
        return EXIT_OK
    try:
        text = api_doc_internal.api_doc_internal_text(payload)
    except ValueError as exc:
        fail(str(exc))
        return EXIT_RENDER_REFUSED
    write_stdout(text)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
