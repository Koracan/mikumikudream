#!/usr/bin/env python3
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from tools.portable import check_portable          # noqa: E402
from tools.runtime import deploy_crt              # noqa: E402
from tools.runtime import deploy_qt               # noqa: E402
from tools.portable import pack_portable           # noqa: E402
from tools.portable import portable_common as common   # noqa: E402
from tools.runtime import python_embed            # noqa: E402
from tools.runtime import verify_qt               # noqa: E402

from gui_shell_support import DISPLAY_PLATFORM  # noqa: E402

import tmp_root

PYTHON = sys.executable
MISE = "mise"
TMP = tmp_root.tmp_dir("portable")
STAGE_ROOT = os.path.join(TMP, "stage")
DIST = os.path.join(TMP, "dist")
CLEAN_ROOT = tmp_root.outside_tmp_dir("mmdm-portable-accept")
PORTABLE_EXE_DIR = os.path.abspath(os.path.join(
    ROOT, os.environ.get(pack_portable.EXE_DIR_ENV) or os.path.join("build", "portable-build")))

PACK_TIMEOUT = 1800
BUILD_TIMEOUT = 3600

#: 整个 run 预打包出来的那份归档怎么交给子模块；归档的格式跟平台走，所以名字里不写格式。
PACKAGE_ARCHIVE_ENV = "MMDM_TEST_PACKAGE_ARCHIVE"

#: QT_QPA_PLATFORM 收的是插件的键而不是它的文件名；这一格只在一处定义（gui_shell_support）。
QPA_PLATFORM = DISPLAY_PLATFORM
#: 包里必需的那一份平台插件（相对包根），与白名单的第一组同步：删掉它，判定必须点名这一条。
PLATFORM_PLUGIN_DIR, _PLATFORM_PLUGIN_NAMES = common.QT_PLUGIN_WHITELIST[0]
PLATFORM_PLUGIN_REL = PLATFORM_PLUGIN_DIR + "/" + _PLATFORM_PLUGIN_NAMES[0]

#: 真窗口那一跑要这台机器的显示会话：它不是构建树的一部分，净化环境时按名字放行。
DISPLAY_ENV = ("DISPLAY", "XAUTHORITY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "XDG_SESSION_TYPE")


def display_env():
    return {name: os.environ[name] for name in DISPLAY_ENV if os.environ.get(name)}
PACKAGE_STAGE_ENV = "MMDM_TEST_PACKAGE_STAGE"


def _skip(reason):
    raise unittest.SkipTest(reason)


def portable_build_available():
    missing = [name for name, _package in common.EXE_MAP
               if not os.path.isfile(os.path.join(PORTABLE_EXE_DIR, name))]
    return (not missing), missing


def portable_build_reason(missing):
    return ("the portable build products are not there: %s is missing %s\n"
            "  paths searched: %s ($%s can override it)\n"
            "  fetch back with: mise run portable-build\n"
            "  (it sets MMDM_BUILD_DIR=%s and MMDM_PORTABLE_BUILD=ON, then calls mise run build;\n"
            "   without MMDM_QT_ROOT the GUI target takes no part in the build => mmdm_gui.exe will be missing)"
            % (PORTABLE_EXE_DIR, ", ".join(missing), PORTABLE_EXE_DIR,
               pack_portable.EXE_DIR_ENV, PORTABLE_EXE_DIR))


def package_prerequisites():
    ok, missing = portable_build_available()
    if not ok:
        return False, portable_build_reason(missing)
    try:
        deploy_qt.require_qt()
    except deploy_qt.QtUnavailable as exc:
        return False, str(exc)
    try:
        python_embed.require()
    except (python_embed.PythonEmbedUnavailable, python_embed.PythonEmbedBroken) as exc:
        return False, str(exc)
    if common.IS_WINDOWS:
        try:
            deploy_crt.require_crt_dir()
        except deploy_crt.CrtUnavailable as exc:
            return False, str(exc)
    return True, ""


def require_qt(_testcase=None):
    try:
        return deploy_qt.require_qt()
    except deploy_qt.QtUnavailable as exc:
        _skip(str(exc))


def require_python_embed(_testcase=None):
    try:
        return python_embed.require()
    except (python_embed.PythonEmbedUnavailable, python_embed.PythonEmbedBroken) as exc:
        _skip(str(exc))


def require_crt(_testcase=None):
    """-> (目录, 说法, 工具集)；本平台没有 app-local 的 C/C++ 运行库（docs/build/portable.md 说了为什么）。"""
    if not common.IS_WINDOWS:
        return "", ("this platform has no app-local C/C++ runtime: glibc and libstdc++ come from the "
                     "distribution and the package carries no second copy"), ""
    try:
        path, label, _cands, toolset = deploy_crt.require_crt_dir()
        return path, label, toolset
    except deploy_crt.CrtUnavailable as exc:
        _skip(str(exc))


def require_portable_build(_testcase=None):
    ok, missing = portable_build_available()
    if not ok:
        _skip(portable_build_reason(missing))
    return PORTABLE_EXE_DIR


def package_paths(exe_dir=None, stage_root=None, dist=None):
    version = common.project_version() or "0.0.0"
    name = pack_portable.package_name(version)
    return (os.path.join(dist or DIST, name + common.ARCHIVE_SUFFIX),
            os.path.join(stage_root or STAGE_ROOT, name))


def pack_argv(exe_dir=None, stage_root=None, dist=None, extra=()):
    return [PYTHON, os.path.join(TOOLS, "portable", "pack_portable.py"),
            "--exe-dir", exe_dir or PORTABLE_EXE_DIR,
            "--stage-root", stage_root or STAGE_ROOT,
            "--dist", dist or DIST] + list(extra)


def package_handoff():
    zip_path = os.environ.get(PACKAGE_ARCHIVE_ENV)
    stage = os.environ.get(PACKAGE_STAGE_ENV)
    if not zip_path or not stage:
        return None
    if not os.path.isfile(zip_path) or not os.path.isfile(os.path.join(stage, common.MANIFEST_NAME)):
        return None
    return zip_path, stage


def run_pack(exe_dir=None, stage_root=None, dist=None, extra=()):
    argv = pack_argv(exe_dir, stage_root, dist, extra)
    dist = dist or DIST
    version = common.project_version() or "0.0.0"
    name = pack_portable.package_name(version)
    try:
        proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "cannot run the packaging script: %s" % exc, None
    return (proc.returncode, (proc.stdout or "") + (proc.stderr or ""),
            os.path.join(dist, name + common.ARCHIVE_SUFFIX))


def package(_testcase=None, extra=()):
    handoff = package_handoff() if not extra else None
    if handoff is not None:
        return handoff[0], handoff[1], "[STAGE] using the one the whole run prestage packaged: %s" % handoff[0]
    require_qt()
    require_python_embed()
    require_crt()
    exe_dir = require_portable_build()
    if not os.path.isfile(os.path.join(exe_dir, common.GUI_BUILD_NAME)):
        _skip("the portable build does not contain %s (did the GUI target take no part in the build?): %s\n"
              "  fetch back with: mise run portable-build (MMDM_QT_ROOT=... has to be given first)"
              % (common.GUI_BUILD_NAME, exe_dir))
    zip_path, stage = package_paths()
    rc, blob, _zip = run_pack(exe_dir, extra=extra)
    if rc == 4:
        _skip("the packaging script says something is missing (rc=4):\n" + blob)
    if rc != 0:
        raise AssertionError("packaging failed (rc=%d):\n%s" % (rc, blob))
    return zip_path, stage, blob


_PACKAGE_CACHE = {}


def package_once(testcase, extra=()):
    if "result" not in _PACKAGE_CACHE:
        _PACKAGE_CACHE["result"] = package(testcase, extra=extra)
    return _PACKAGE_CACHE["result"]


def unpack_to(archive, dest):
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest, exist_ok=True)
    names = common.extract_archive(archive, dest)
    tops = {name.split("/", 1)[0] for name in names}
    if len(tops) != 1:
        raise AssertionError("the archive does not have a single top-level directory: %r" % sorted(tops))
    return os.path.join(dest, tops.pop())
KEEP_ENV = common.KEEP_ENV
purified_env = common.purified_env


def run_in(testcase, argv, cwd, env=None):
    try:
        return subprocess.run(argv, cwd=cwd, env=env if env is not None else purified_env(),
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError) as exc:
        testcase.fail("cannot run %r: %s" % (argv, exc))
