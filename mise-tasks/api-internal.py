#!/usr/bin/env python
#MISE description="Internal operator catalog, render to stdout"
"""渲染某一个程序的内部算子表到 stdout。

缺省读窗口程序 mmdm_gui.exe 的 --api-json；--exe / $MMDM_EXE 可点名别的程序，没有静默回退。
stdout 只有文档；stderr 一行 [INFO] program=<程序的绝对路径>，指明这一趟读的是谁。

退出码：0 绿 / 2 缺省程序不在 / 3 Qt 不在 / 4 程序起不来或输出不是 JSON / 5 渲染拒绝。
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
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from tools.package_docs import api_doc_internal  # noqa: E402
from tools.runtime import verify_qt  # noqa: E402
from tools.portable import portable_common as common  # noqa: E402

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
    """文档行尾恒为 LF，是接口的一部分：必须写字节，不能走文本层（会把 LF 翻成 CRLF）。"""
    sys.stdout.buffer.write(text.encode("utf-8"))
    sys.stdout.buffer.flush()


def default_program(environ=None):
    """environ 给定就按它读，不改进程环境。"""
    values = os.environ if environ is None else environ
    named = values.get(ENV_EXE)
    if named:
        return named
    build = values.get(ENV_BUILD) or os.path.join(ROOT, BUILD_DIR)
    if not os.path.isabs(build):
        build = os.path.join(ROOT, build)
    return os.path.join(build, common.GUI_BUILD_NAME)


def the_command_line(program):
    """/d 关掉 AutoRun：它会往 stdout 混进横幅，破坏要被 json 解析的输出。"""
    if os.path.splitext(program)[1].lower() in (".cmd", ".bat"):
        return [os.environ.get("COMSPEC") or "cmd.exe", "/d", "/c", program, "--api-json"]
    return [program, "--api-json"]


def read_the_exit(program, qt_bin):
    """-> (payload 或 None, 退出码)。Qt 的 bin 进 PATH：那个程序链着那些 DLL，开发版构建目录里没有。"""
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
                 % verify_qt.ENV_QT_ROOT)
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
                 % verify_qt.ENV_QT_ROOT)
            fail("  or name another program with --exe / %s (there is no fallback: a list rendered"
                 " from another front end would be a different list)" % ENV_EXE)
            return EXIT_NO_PROGRAM
        root, rc = verify_qt.qt_root()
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
