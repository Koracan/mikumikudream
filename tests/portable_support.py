#!/usr/bin/env python3
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import check_portable          # noqa: E402
import deploy_crt              # noqa: E402
import deploy_qt               # noqa: E402
import pack_portable           # noqa: E402
import portable_common as common   # noqa: E402
import python_embed            # noqa: E402
import verify_qt               # noqa: E402

PYTHON = sys.executable
TMP = os.path.join(ROOT, "build", "test-tmp", "portable")
STAGE_ROOT = os.path.join(TMP, "stage")
DIST = os.path.join(TMP, "dist")
CLEAN_ROOT = os.path.join(os.environ.get("TEMP") or TMP, "mmdm-portable-accept")
PORTABLE_EXE_DIR = os.path.join(ROOT, "build", "portable-build")

PACK_TIMEOUT = 1800
BUILD_TIMEOUT = 3600


def portable_build_available():
    missing = [name for name, _package in common.EXE_MAP
               if not os.path.isfile(os.path.join(PORTABLE_EXE_DIR, name))]
    return (not missing), missing


def portable_build_reason(missing):
    return ("便携构建的产物不在：%s 里缺 %s\n"
            "  找过的地方：%s（$%s 可以覆盖）\n"
            "  取回：cmd //c \"tools\\pack.bat\" --build-only\n"
            "  （它设 MMDM_BUILD_DIR=%s 与 MMDM_PORTABLE_BUILD=ON，再调 tools\\build.bat；\n"
            "   没设 MMDM_QT_ROOT 时 GUI 目标不参与构建 ⇒ 会缺 mmdm_gui.exe）"
            % (PORTABLE_EXE_DIR, ", ".join(missing), PORTABLE_EXE_DIR,
               pack_portable.EXE_DIR_ENV, PORTABLE_EXE_DIR))


def require_qt(testcase):
    try:
        return deploy_qt.require_qt()
    except deploy_qt.QtUnavailable as exc:
        testcase.skipTest(str(exc))


def require_python_embed(testcase):
    try:
        return python_embed.require()
    except (python_embed.PythonEmbedUnavailable, python_embed.PythonEmbedBroken) as exc:
        testcase.skipTest(str(exc))


def require_crt(testcase):
    try:
        path, label, _cands, toolset = deploy_crt.require_crt_dir()
        return path, label, toolset
    except deploy_crt.CrtUnavailable as exc:
        testcase.skipTest(str(exc))


def require_portable_build(testcase):
    ok, missing = portable_build_available()
    if not ok:
        testcase.skipTest(portable_build_reason(missing))
    return PORTABLE_EXE_DIR


def build_portable(timeout=BUILD_TIMEOUT):
    bat = os.path.join(TOOLS, "pack.bat")
    env = dict(os.environ)
    env["MSYS_NO_PATHCONV"] = "1"
    try:
        proc = subprocess.run(["cmd", "/c", bat, "--build-only"], cwd=ROOT, env=env,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "跑不动 %s：%s" % (bat, exc)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def run_pack(exe_dir=None, stage_root=None, dist=None, extra=(), timeout=PACK_TIMEOUT):
    exe_dir = exe_dir or PORTABLE_EXE_DIR
    stage_root = stage_root or STAGE_ROOT
    dist = dist or DIST
    version = common.project_version() or "0.0.0"
    name = pack_portable.package_name(version)
    argv = [PYTHON, os.path.join(TOOLS, "pack_portable.py"),
            "--exe-dir", exe_dir, "--stage-root", stage_root, "--dist", dist] + list(extra)
    try:
        proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "跑不动打包脚本：%s" % exc, None
    return proc.returncode, (proc.stdout or "") + (proc.stderr or ""), os.path.join(dist, name + ".zip")


def package(testcase, extra=()):
    require_qt(testcase)
    require_python_embed(testcase)
    require_crt(testcase)
    exe_dir = require_portable_build(testcase)
    if not os.path.isfile(os.path.join(exe_dir, common.GUI_BUILD_NAME)):
        testcase.skipTest("便携构建里没有 %s（GUI 目标没参与构建？）：%s\n  取回：cmd //c "
                          "\"tools\\pack.bat\" --build-only（要先 set MMDM_QT_ROOT=...）"
                          % (common.GUI_BUILD_NAME, exe_dir))
    version = common.project_version() or "0.0.0"
    name = pack_portable.package_name(version)
    rc, blob, zip_path = run_pack(exe_dir, extra=extra)
    if rc == 4:
        testcase.skipTest("打包脚本说缺东西（rc=4）：\n" + blob)
    if rc != 0:
        raise AssertionError("打包失败了（rc=%d）：\n%s" % (rc, blob))
    return zip_path, os.path.join(STAGE_ROOT, name), blob


_PACKAGE_CACHE = {}


def package_once(testcase, extra=()):
    if "result" not in _PACKAGE_CACHE:
        _PACKAGE_CACHE["result"] = package(testcase, extra=extra)
    return _PACKAGE_CACHE["result"]


def stale_package():
    result = _PACKAGE_CACHE.get("result")
    if not result:
        return True
    zip_path, stage, _blob = result
    return not (os.path.isfile(zip_path) and os.path.isfile(os.path.join(stage, common.MANIFEST_NAME)))


def unpack_to(zip_path, dest):
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest, exist_ok=True)
    names = common.extract_zip(zip_path, dest)
    tops = {name.split("/", 1)[0] for name in names}
    if len(tops) != 1:
        raise AssertionError("zip 里不是单层目录：%r" % sorted(tops))
    return os.path.join(dest, tops.pop())
KEEP_ENV = common.KEEP_ENV
purified_env = common.purified_env


def run_in(testcase, argv, cwd, env=None, timeout=900):
    try:
        return subprocess.run(argv, cwd=cwd, env=env if env is not None else purified_env(),
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        testcase.fail("跑不动 %r：%s" % (argv, exc))
