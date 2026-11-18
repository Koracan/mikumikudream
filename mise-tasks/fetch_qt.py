#!/usr/bin/env python
#MISE description="取回钉住的 Qt（6.11.2 / win64_msvc2022_64 或 linux_gcc_64 / qtbase + qtdeclarative，aqtinstall 也钉死）到 .dsh/qt"
"""从零取回**钉住的** Qt：安装什么（版本 / arch / archives / aqtinstall 的 commit + tarball sha256）
全都住在 tools/verify_qt.py 这一份里，装完再由它判一次（stamp 与 pin 必须逐项相等）。

要装十几分钟 ⇒ 适合放后台并重定向日志：
    mise run fetch_qt > build/logs/fetch_qt.log 2>&1

pip 显式给 --index-url https://pypi.org/simple：本机的 pip 配置可能指着某个镜像，而那个镜像
解不出 aqtinstall；一份钉死的配方不许继承机器上碰巧配了什么。

退出码：0 绿（已装且过了校验也算）/ 1 pinned CPython 不在或 pin 不符 / 2 校验器不在 /
        3 venv 建不起来 / 4 钉住的 aqtinstall 装不上 / 5 装完没有 aqt.exe / 6 aqt install-qt 失败 /
        7 装完没通过 tools/verify_qt.py / 8 下载失败 / 9 tarball 的 sha256 不符 / 10 建不了下载目录。
"""
import os
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import hashing  # noqa: E402 —— sha256 只有一份实现）
import pinned_python  # noqa: E402
import verify_qt  # noqa: E402 —— 版本 / arch / archives / aqtinstall 的 pin 都在那里

VERIFIER = os.path.join(ROOT, "tools", "verify_qt.py")

ENV_QT_OUT = "MMDM_QT_OUT"
ENV_FORCE = "MMDM_QT_FORCE"

EXIT_OK = 0
EXIT_PYTHON = 1
EXIT_NO_VERIFIER = 2
EXIT_VENV = 3
EXIT_PIP = 4
EXIT_NO_AQT = 5
EXIT_AQT = 6
EXIT_VERIFY = 7
EXIT_DOWNLOAD = 8
EXIT_HASH = 9
EXIT_MKDIR = 10


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def download(url, dest):
    """urllib 而不是 curl：少一个外部依赖，也少一层转义。（registry proxy 照环境走。）"""
    try:
        with urllib.request.urlopen(url) as response, open(dest, "wb") as handle:
            handle.write(response.read())
    except Exception as exc:  # noqa: BLE001 —— 任何下载侧失败都归到 rc=8，判词里带 URL
        fail("download failed: %s（%s）" % (url, exc))
        return False
    return True


def already_installed(python, qt_root):
    """已装且过了 pin ⇒ 这次什么都不做。判据是校验器自己（stamp 与 pin 逐项相等）。"""
    if env_force():
        return False
    if not os.path.isfile(os.path.join(qt_root, verify_qt.STAMP_NAME)):
        return False
    return subprocess.run([python, VERIFIER, "--root", qt_root], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0


def env_force():
    return os.environ.get(ENV_FORCE, "") not in ("", "0")


def unloadable_platform_plugins(qt_root):
    """Linux: the shared libraries the platform plugins cannot find (ldd's "not found" lines).

    A window that will not open is most often the machine missing the xcb pieces, not a wrong Qt; naming them
    beats Qt's own "could not load the Qt platform plugin xcb". A machine without ldd says nothing here.
    """
    if os.name == "nt":
        return []
    missing = []
    for name in ("libqxcb.so", "libqoffscreen.so"):
        path = os.path.join(qt_root, "plugins", "platforms", name)
        if not os.path.isfile(path):
            continue
        try:
            proc = subprocess.run(["ldd", path], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace")
        except OSError:
            return []
        for line in (proc.stdout or "").splitlines():
            entry = "%s needs %s" % (name, line.strip()) if "not found" in line else ""
            if entry and entry not in missing:
                missing.append(entry)
    return missing


def installed_aqt_version(venv_python):
    """Ask the venv itself which aqtinstall it got (None if it cannot answer).

    pip installs into the venv, so the metadata is only visible to that interpreter: asking this process
    gets PackageNotFoundError, and that traceback names no cause.
    """
    try:
        proc = subprocess.run([venv_python, "-c",
                               "import importlib.metadata as m; print(m.version('aqtinstall'))"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


def main():
    python, rc = pinned_python.check(exit_missing=EXIT_PYTHON, exit_no_checker=EXIT_NO_VERIFIER,
                                    exit_pin=EXIT_PYTHON)
    if rc != EXIT_OK:
        return rc
    qt_out = os.path.abspath(os.environ.get(ENV_QT_OUT) or os.path.join(ROOT, ".dsh", "qt"))
    qt_root = os.path.join(qt_out, verify_qt.QT_VERSION, verify_qt.QT_DIR_NAME)
    venv = os.path.join(qt_out, "venv")
    downloads = os.path.join(qt_out, "downloads")
    tarball = os.path.join(downloads, "aqtinstall-%s.tar.gz" % verify_qt.AQTINSTALL_COMMIT)

    if already_installed(python, qt_root):
        print("[INFO] Qt %s %s already installed and verified: %s"
              % (verify_qt.QT_VERSION, verify_qt.QT_ARCH, qt_root))
        print("[INFO] set %s=1 to reinstall" % ENV_FORCE)
        return EXIT_OK

    archives = " ".join(verify_qt.QT_ARCHIVES)
    print("[INFO] Qt %s / %s / archives=%s / aqtinstall git+%s"
          % (verify_qt.QT_VERSION, verify_qt.QT_ARCH, archives, verify_qt.AQTINSTALL_COMMIT))
    print("[INFO] install root %s" % qt_root)

    venv_python = os.path.join(venv, "Scripts" if os.name == "nt" else "bin",
                              "python.exe" if os.name == "nt" else "python")
    if not os.path.isfile(venv_python):
        print("[INFO] create venv %s" % venv)
        os.makedirs(qt_out, exist_ok=True)
        if subprocess.run([python, "-m", "venv", venv]).returncode != 0:
            fail("venv creation failed: %s -m venv %s" % (python, venv))
            return EXIT_VENV

    try:
        os.makedirs(downloads, exist_ok=True)
    except OSError:
        pass
    if not os.path.isdir(downloads):
        fail("cannot create %s" % downloads)
        return EXIT_MKDIR

    if not os.path.isfile(tarball):
        print("[INFO] download %s" % verify_qt.AQTINSTALL_TARBALL)
        if not download(verify_qt.AQTINSTALL_TARBALL, tarball):
            return EXIT_DOWNLOAD
    size = os.path.getsize(tarball)
    digest = hashing.sha256_file(tarball)
    print("[INFO] %s %d bytes sha256 %s" % (tarball, size, digest))
    if digest != verify_qt.AQTINSTALL_TARBALL_SHA256:
        fail("the aqtinstall tarball does not match the pinned sha256 %s (got %s)"
             % (verify_qt.AQTINSTALL_TARBALL_SHA256, digest))
        return EXIT_HASH

    print("[INFO] pip install the pinned aqtinstall source (SETUPTOOLS_SCM_PRETEND_VERSION=%s)"
          % verify_qt.AQTINSTALL_VERSION)
    env = dict(os.environ, SETUPTOOLS_SCM_PRETEND_VERSION=verify_qt.AQTINSTALL_VERSION)
    if subprocess.run([venv_python, "-m", "pip", "install", "--disable-pip-version-check",
                       "--index-url", "https://pypi.org/simple", tarball], env=env).returncode != 0:
        fail("pip install of the pinned aqtinstall source failed")
        return EXIT_PIP
    installed = installed_aqt_version(venv_python)
    print("[INFO] aqtinstall version: %s (pinned git+%s)"
          % (installed, verify_qt.AQTINSTALL_COMMIT))
    if installed != verify_qt.AQTINSTALL_VERSION:
        fail("installed aqtinstall version is not the pinned %s (git+%s)"
             % (verify_qt.AQTINSTALL_VERSION, verify_qt.AQTINSTALL_COMMIT))
        return EXIT_NO_AQT
    aqt = os.path.join(venv, "Scripts" if os.name == "nt" else "bin",
                       "aqt.exe" if os.name == "nt" else "aqt")
    if not os.path.isfile(aqt):
        fail("aqt is missing after pip install: %s" % aqt)
        return EXIT_NO_AQT

    platform_name = "windows" if os.name == "nt" else "linux"
    print("[INFO] aqt install-qt %s desktop %s %s --archives %s"
          % (platform_name, verify_qt.QT_VERSION, verify_qt.QT_ARCH, archives))
    # aqt 会把 aqtinstall.log 写进 CWD：cwd 定在（被 gitignore 的）安装树里，仓库根保持干净。
    #   --archives 收的是多个 argv 元素：一个带空格的词会被当成一个不存在的档案名，而 aqt 可能照旧 rc=0。
    argv = [aqt, "install-qt", platform_name,
            "desktop", verify_qt.QT_VERSION, verify_qt.QT_ARCH, "--archives",
            *verify_qt.QT_ARCHIVES, "--outputdir", qt_out, "--timeout", "30"]
    if subprocess.run(argv, cwd=qt_out).returncode != 0:
        fail("aqt install-qt failed; nothing was stamped")
        return EXIT_AQT

    print("[INFO] write + check the install record (%s)" % verify_qt.STAMP_NAME)
    #   安装记录里的 archives 是逗号分隔的（verify_qt.py 的 --archives 按逗号切）。
    rc = subprocess.run([python, VERIFIER, "--root", qt_root, "--write-stamp", "--archives",
                         ",".join(verify_qt.QT_ARCHIVES),
                         "--aqt-commit", verify_qt.AQTINSTALL_COMMIT]).returncode
    if rc != 0:
        fail("the freshly installed Qt did not pass tools/verify_qt.py (rc=%d); no stamp was written"
             % rc)
        return EXIT_VERIFY

    missing_libraries = unloadable_platform_plugins(qt_root)
    for line in missing_libraries:
        fail("a platform plugin cannot load its shared libraries: " + line)
    if missing_libraries:
        print("[WARN] the window cannot open until the distribution packages that provide those libraries are"
              " installed; the rest of this install is fine", file=sys.stderr)

    print("[OK] Qt %s %s archives=%s installed at %s"
          % (verify_qt.QT_VERSION, verify_qt.QT_ARCH, archives, qt_root))
    print("[INFO] build the GUI with: MMDM_QT_ROOT=%s mise run build" % qt_root)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())

