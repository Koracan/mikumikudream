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

from tools.portable import portable_common as common   # noqa: E402
from tools.runtime import deploy_crt              # noqa: E402
from tools.runtime import deploy_qt               # noqa: E402
from tools.runtime import pip_wheels              # noqa: E402
from tools.runtime import python_embed            # noqa: E402

from gui_shell_support import DISPLAY_PLATFORM  # noqa: E402

import tmp_root

PYTHON = sys.executable
MISE = "mise"
EXE_DIR_ENV = "MMDM_PACK_EXE_DIR"
TMP = tmp_root.tmp_dir("portable")
DIST = os.path.join(TMP, "dist")
PORTABLE_EXE_DIR = os.path.abspath(os.path.join(
    ROOT, os.environ.get(EXE_DIR_ENV) or os.path.join("build", "portable-build")))

PACK_TIMEOUT = 1800
BUILD_TIMEOUT = 3600

PACKAGE_ARCHIVE_ENV = "MMDM_TEST_PACKAGE_ARCHIVE"
PACKAGE_ROOT_ENV = "MMDM_TEST_PACKAGE_ROOT"

QPA_PLATFORM = DISPLAY_PLATFORM
PLATFORM_PLUGIN_DIR, _PLATFORM_PLUGIN_NAMES = common.QT_PLUGIN_WHITELIST[0]
PLATFORM_PLUGIN_REL = PLATFORM_PLUGIN_DIR + "/" + _PLATFORM_PLUGIN_NAMES[0]

DISPLAY_ENV = ("DISPLAY", "XAUTHORITY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "XDG_SESSION_TYPE")


def display_env():
    return {name: os.environ[name] for name in DISPLAY_ENV if os.environ.get(name)}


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
            "   without an installed Qt (mise run fetch_qt, or MMDM_QT_ROOT) the GUI target takes no part"
            " in the build => mmdm_gui.exe will be missing)"
            % (PORTABLE_EXE_DIR, ", ".join(missing), PORTABLE_EXE_DIR,
               EXE_DIR_ENV, PORTABLE_EXE_DIR))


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


def package_name(version):
    from tools.portable import pack_portable
    return pack_portable.package_name(version)


def package_paths(exe_dir=None, dist=None):
    version = common.project_version() or "0.0.0"
    name = package_name(version)
    dist = dist or DIST
    return (os.path.join(dist, name + common.ARCHIVE_SUFFIX),
            os.path.join(dist, name))


def pack_argv(exe_dir=None, dist=None, extra=()):
    return [PYTHON, os.path.join(TOOLS, "portable", "pack_portable.py"),
            "--exe-dir", exe_dir or PORTABLE_EXE_DIR,
            "--dist", dist or DIST] + list(extra)


def package_handoff():
    archive = os.environ.get(PACKAGE_ARCHIVE_ENV)
    root = os.environ.get(PACKAGE_ROOT_ENV)
    if not archive or not root:
        return None
    if not os.path.isfile(archive) or not os.path.isdir(root):
        return None
    return archive, root


def prepare_handoff(exe_dir=None, dist=None):
    archive, _install = package_paths(exe_dir, dist)
    root = unpack_to(archive, tmp_root.outside_tmp_dir("mmdm-pack-unpack"))
    return {PACKAGE_ARCHIVE_ENV: archive, PACKAGE_ROOT_ENV: root}, [archive, root]


def reset_dist(dist=None):
    dist = dist or DIST
    if os.path.isdir(dist):
        shutil.rmtree(dist, ignore_errors=True)


def run_pack(exe_dir=None, dist=None, extra=()):
    reset_dist(dist)
    argv = pack_argv(exe_dir, dist, extra)
    try:
        proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "cannot run the packaging script: %s" % exc, None
    archive, _install = package_paths(exe_dir, dist)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or ""), archive


def package(_testcase=None, extra=()):
    handoff = package_handoff() if not extra else None
    if handoff is not None:
        return handoff[0], handoff[1], "[STAGE] using the one the whole run packed: %s" % handoff[0]
    require_qt()
    require_python_embed()
    require_crt()
    exe_dir = require_portable_build()
    if not os.path.isfile(os.path.join(exe_dir, common.GUI_BUILD_NAME)):
        _skip("the portable build does not contain %s (did the GUI target take no part in the build?): %s\n"
              "  install Qt first (mise run fetch_qt) and fetch back with: mise run portable-build"
              % (common.GUI_BUILD_NAME, exe_dir))
    archive, _install = package_paths()
    rc, blob, _archive = run_pack(exe_dir, extra=extra)
    if rc == 4:
        _skip("the packaging script says something is missing (rc=4):\n" + blob)
    if rc != 0:
        raise AssertionError("packaging failed (rc=%d):\n%s" % (rc, blob))
    root = unpack_to(archive, tmp_root.outside_tmp_dir("mmdm-portable-package"))
    return archive, root, blob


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


def is_qt_debug_binary(rel, base, whitelisted):
    if not common.IS_WINDOWS:
        if not base.startswith("lib") or ".so" not in base:
            return False
        suffix_at = base.index(".so")
        stem = base[len("lib"):suffix_at]
        if not stem.endswith("d"):
            return False
        return ("lib" + stem[:-1] + base[suffix_at:]) in whitelisted
    if not base.endswith("d.dll"):
        return False
    release = base[:-5] + ".dll"
    if release in whitelisted:
        return True
    if base.startswith("qt6"):
        return True
    return False


def check_forbidden(root):
    hits = []
    whitelisted = {os.path.basename(name).lower() for name in common.QT_LIBRARY_WHITELIST}
    for _directory, names in common.QT_PLUGIN_WHITELIST:
        for name in names:
            whitelisted.add(name.lower())
    for rel in common.walk_files(root):
        parts = rel.split("/")
        base = parts[-1].lower()
        forbidden = next((part.lower() for part in parts[:-1] if part.lower() in common.QT_FORBIDDEN_DIRS), None)
        if forbidden is not None:
            hits.append("%s (%s must not go into the package)" % (rel, forbidden))
            continue
        if base in [name.lower() for name in common.QT_FORBIDDEN_NAMES]:
            hits.append("%s (%s must not go into the package)" % (rel, base))
            continue
        if is_qt_debug_binary(rel, base, whitelisted):
            hits.append("%s (a Qt debug DLL: %s must not go into the package)" % (rel, base))
    lines = ["[FAIL] things that must not be in the package: %s" % item for item in hits]
    if hits:
        return 2, lines
    return 0, ["[OK] everything outside the whitelist is absent (sqldrivers / translations / the forbidden names / debug builds)"]


def check_licenses(root):
    notices = os.path.join(root, "licenses", "THIRD_PARTY_NOTICES")
    if not os.path.isfile(notices):
        return 2, ["[FAIL] the package has no licenses/THIRD_PARTY_NOTICES"]
    with open(notices, encoding="utf-8", errors="replace") as handle:
        blob = handle.read()
    lines = []
    for component, _needles in common.THIRD_PARTY_COMPONENTS:
        if component not in blob:
            lines.append("[FAIL] THIRD_PARTY_NOTICES has no entry for %s (the package has it, so it has to be declared)"
                         % component)
    vendor = os.path.join(root, pip_wheels.VENDOR_DIR_NAME)
    for name, rel in (("Pip-LICENSE.txt", pip_wheels.DIST_INFO_NAME + "/licenses/LICENSE.txt"),
                      ("Pip-AUTHORS.txt", pip_wheels.DIST_INFO_NAME + "/licenses/AUTHORS.txt")):
        source = os.path.join(vendor, rel.replace("/", os.sep))
        target = os.path.join(root, "licenses", name)
        if not os.path.isfile(source):
            lines.append("[FAIL] the package has no %s/%s (the bundled pip's own license text)"
                         % (pip_wheels.VENDOR_DIR_NAME, rel))
        elif not os.path.isfile(target):
            lines.append("[FAIL] the package has no licenses/%s" % name)
        elif common.sha256_file(source) != common.sha256_file(target):
            lines.append("[FAIL] licenses/%s is not the staged pip tree's own %s" % (name, rel))
    offer = os.path.join(root, "licenses", "Qt-SOURCE-OFFER.txt")
    if not os.path.isfile(offer):
        lines.append("[FAIL] the package has no licenses/Qt-SOURCE-OFFER.txt (the LGPLv3 source offer)")
    else:
        with open(offer, encoding="utf-8", errors="replace") as handle:
            offer_text = handle.read()
        for needle in ("qtbase", "qt.io", "sha256", "pyside"):
            if needle not in offer_text:
                lines.append("[FAIL] Qt-SOURCE-OFFER.txt is missing %r (the source offer / the qtbase-only statement)"
                             % needle)
    if lines:
        return 2, lines
    return 0, ["[OK] the licenses are complete: %d licenses/statements, %d third-party components all have an entry in THIRD_PARTY_NOTICES"
               % (len(common.LICENSE_ENTRIES), len(common.THIRD_PARTY_COMPONENTS))]
