@echo off
rem Fetch the PINNED Qt and nothing else. One command, from scratch, on a machine that never had Qt.
rem
rem WHAT IS PINNED (ticket 12; the pin lives in TWO places on purpose -- see the note below):
rem   Qt 6.11.2 / win64_msvc2022_64 / --archives qtbase   (no QML; dynamic linking per ADR-0005)
rem   aqtinstall git+7e5a5c3d95cf962cfc2f36c86ffa0d2c07f1a0d4  (the installer is pinned too)
rem Install root: <repo>\.dsh\qt\6.11.2\msvc2022_64  (.dsh is gitignored; hundreds of MB never enter git)
rem
rem WHY THE INSTALLER PIN IS A COMMIT AND NOT "aqtinstall==3.3.0" (measured 2026-09, this repo):
rem   * PyPI's newest release is 3.3.0 and it CANNOT install Qt 6.11.2 on Windows at all. It builds the
rem     repository folder from the version alone, so it asks for
rem       .../windows_x86/desktop/qt6_6112/qt6_6112/Updates.xml   -> HTTP 404
rem     Qt 6.11+ dropped that per-version folder: the listing has only qt6_6112_msvc2022_64/ etc.
rem     aqt 3.3.0 fails with "Failed to locate XML data for Qt version '6.11.2'." (see the log).
rem   * aqtinstall commit 7e5a5c3d95cf "Support Qt 6.11+ for Windows x64" (2026-03-01) is the first
rem     one that appends the arch suffix for win64_* on Qt >= 6.11. Its dry run resolves
rem       .../qt6_6112/qt6_6112_msvc2022_64/qt.qt6.6112.win64_msvc2022_64/6.11.2-0-202608131017qtbase-...7z
rem     so the pin is that commit, installed from the GitHub archive tarball whose sha256 is pinned
rem     below (a commit plus a tarball sha256 is a stronger pin than a PyPI version anyway).
rem   * The tarball has no .git, so setuptools_scm cannot derive a version; we feed it
rem     SETUPTOOLS_SCM_PRETEND_VERSION=3.3.1.dev79 = "v3.3.0 + 79 commits" (git describe's answer).
rem
rem The download is ~17 MB for the installer + ~100 MB for Qt and takes minutes: run it in the
rem background and redirect the log, e.g.   cmd //c "tools\fetch_qt.bat" > build\logs\fetch_qt.log 2>&1
rem
rem EXIT-CODE DISCIPLINE: same rule as build.bat -- 'call' then capture %ERRORLEVEL% into a variable
rem IMMEDIATELY, never a bare 'if errorlevel 1' (cmd reports -1 for some failures and that is ">= 1"),
rem and never %ERRORLEVEL% inside a parenthesised block (it would be expanded at parse time).
rem
rem The pin is duplicated in tools\verify_qt.py ON PURPOSE: this script decides what to INSTALL,
rem the verifier decides what to ACCEPT. If someone edits the version/arch/archives here and installs
rem anyway, the stamp written at the end disagrees with the verifier and the BUILD goes red.
rem
rem pip gets --index-url https://pypi.org/simple on purpose: the machine-wide pip config points at a
rem mirror (pypi.tuna.tsinghua.edu.cn) that pip 26.1.2 cannot resolve aqtinstall from at all
rem ("No matching distribution found ... from versions: none"), while pypi.org resolves it fine.
rem A pinned recipe must not inherit whatever index the machine happens to be configured with.
rem
rem Env overrides:
rem   MMDM_PYTHON      - the pinned interpreter (the one on PATH is a different patch version, which the pin check refuses)
rem   MMDM_QT_OUT      - where the Qt SDK tree goes (default <repo>\.dsh\qt)
rem   MMDM_QT_FORCE=1  - reinstall even if the existing install already verifies
setlocal

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "QT_VERSION=6.11.2"
set "QT_ARCH=win64_msvc2022_64"
set "QT_DIR=msvc2022_64"
set "QT_ARCHIVES=qtbase"
set "AQT_COMMIT=7e5a5c3d95cf962cfc2f36c86ffa0d2c07f1a0d4"
set "AQT_SCM_VERSION=3.3.1.dev79"
set "AQT_URL=https://github.com/miurahr/aqtinstall/archive/%AQT_COMMIT%.tar.gz"
set "AQT_SHA256=aaa608c6d6dad68b4071a4982bd71833039b76b823b4da8dcf0aeb6624bc7a57"
if not defined MMDM_QT_OUT set "MMDM_QT_OUT=%ROOT%\.dsh\qt"
set "QT_OUT=%MMDM_QT_OUT%"
set "QT_ROOT=%QT_OUT%\%QT_VERSION%\%QT_DIR%"
set "VENV=%QT_OUT%\venv"
set "AQT_TARBALL=%QT_OUT%\downloads\aqtinstall-%AQT_COMMIT%.tar.gz"
if not defined MMDM_PYTHON set "MMDM_PYTHON=C:\Users\korac\AppData\Local\Programs\Python\Python314\python.exe"
set "VERIFY=%ROOT%\tools\verify_qt.py"

if not exist "%MMDM_PYTHON%" goto :no_python
if not exist "%VERIFY%" goto :no_verifier

rem --- skip when the existing install already passes the pin check ---
if not defined MMDM_QT_FORCE goto :check_existing
goto :install
:check_existing
if not exist "%QT_ROOT%\mmdm_qt_stamp.json" goto :install
"%MMDM_PYTHON%" "%VERIFY%" --root "%QT_ROOT%" >nul 2>nul
set "VR=%ERRORLEVEL%"
if not "%VR%"=="0" goto :install
echo [INFO] Qt %QT_VERSION% %QT_ARCH% already installed and verified: %QT_ROOT%
echo [INFO] set MMDM_QT_FORCE=1 to reinstall
exit /b 0

:install
echo [INFO] Qt %QT_VERSION% / %QT_ARCH% / archives=%QT_ARCHIVES% / aqtinstall git+%AQT_COMMIT%
echo [INFO] install root %QT_ROOT%
echo [INFO] output dir   %QT_OUT%

if exist "%VENV%\Scripts\python.exe" goto :venv_ready
echo [INFO] create venv %VENV%
"%MMDM_PYTHON%" -m venv "%VENV%"
set "VRC=%ERRORLEVEL%"
if not "%VRC%"=="0" goto :venv_failed
:venv_ready
set "VPY=%VENV%\Scripts\python.exe"
set "AQT=%VENV%\Scripts\aqt.exe"

if not exist "%QT_OUT%\downloads" mkdir "%QT_OUT%\downloads"
set "MKD=%ERRORLEVEL%"
if not "%MKD%"=="0" goto :mkdir_failed
if exist "%AQT_TARBALL%" goto :tarball_ready
echo [INFO] download %AQT_URL%
curl -L --fail --silent --show-error -o "%AQT_TARBALL%" "%AQT_URL%"
set "DRC=%ERRORLEVEL%"
if not "%DRC%"=="0" goto :download_failed
:tarball_ready
"%VPY%" -c "import hashlib,sys;d=open(sys.argv[1],'rb').read();h=hashlib.sha256(d).hexdigest();print(sys.argv[1],len(d),'bytes sha256',h);sys.exit(0 if h==sys.argv[2] else 1)" "%AQT_TARBALL%" "%AQT_SHA256%"
set "HRC=%ERRORLEVEL%"
if not "%HRC%"=="0" goto :hash_failed

echo [INFO] pip install the pinned aqtinstall source (SETUPTOOLS_SCM_PRETEND_VERSION=%AQT_SCM_VERSION%)
set "SETUPTOOLS_SCM_PRETEND_VERSION=%AQT_SCM_VERSION%"
"%VPY%" -m pip install --disable-pip-version-check --index-url https://pypi.org/simple "%AQT_TARBALL%"
set "PRC=%ERRORLEVEL%"
if not "%PRC%"=="0" goto :pip_failed
if not exist "%AQT%" goto :no_aqt

rem Version cross-check. Deliberately NOT for/f + findstr: that construction breaks when the
rem quoted interpreter path uses forward slashes (measured: the inner cmd reports
rem "'D:' is not recognized as an internal or external command" and the parsed value ends up as
rem the token "code" from the cmd AutoRun banner "Active code page: 65001"). A python -c call
rem works for either path form and turns a version mismatch into its own exit code.
"%VPY%" -c "import importlib.metadata as m,sys;v=m.version('aqtinstall');print('[INFO] aqtinstall version:',v,'(pinned git+%AQT_COMMIT%)');sys.exit(0 if v=='%AQT_SCM_VERSION%' else 3)"
set "VRC2=%ERRORLEVEL%"
if not "%VRC2%"=="0" goto :version_mismatch

echo [INFO] aqt install-qt windows desktop %QT_VERSION% %QT_ARCH% --archives %QT_ARCHIVES%
rem aqt writes aqtinstall.log into the CWD: run it inside the (gitignored) install tree so the
rem repository root stays clean (git status --short must stay empty -- ticket 12 acceptance 8).
pushd "%QT_OUT%"
call "%AQT%" install-qt windows desktop %QT_VERSION% %QT_ARCH% --archives %QT_ARCHIVES% --outputdir "%QT_OUT%" --timeout 30
popd
set "ARC=%ERRORLEVEL%"
if not "%ARC%"=="0" goto :aqt_failed

echo [INFO] write + check the install record (mmdm_qt_stamp.json)
call "%MMDM_PYTHON%" "%VERIFY%" --root "%QT_ROOT%" --write-stamp --archives %QT_ARCHIVES% --aqt-commit %AQT_COMMIT%
set "SRC=%ERRORLEVEL%"
if not "%SRC%"=="0" goto :verify_failed

echo [OK] Qt %QT_VERSION% %QT_ARCH% archives=%QT_ARCHIVES% installed at %QT_ROOT%
echo [INFO] build the GUI with: set MMDM_QT_ROOT=%QT_ROOT% ^&^& tools\build.bat
exit /b 0

:no_python
echo [FAIL] python not found: "%MMDM_PYTHON%" (set MMDM_PYTHON to the real interpreter) 1>&2
exit /b 1
:no_verifier
echo [FAIL] verifier not found: "%VERIFY%" 1>&2
exit /b 2
:venv_failed
echo [FAIL] venv creation failed (rc=%VRC%): "%MMDM_PYTHON%" -m venv "%VENV%" 1>&2
exit /b 3
:mkdir_failed
echo [FAIL] cannot create "%QT_OUT%\downloads" (rc=%MKD%) 1>&2
exit /b 10

:version_mismatch
echo [FAIL] installed aqtinstall version is not the pinned %AQT_SCM_VERSION% (git+%AQT_COMMIT%) 1>&2
exit /b 11

:download_failed
echo [FAIL] download failed (rc=%DRC%): %AQT_URL% 1>&2
exit /b 8
:hash_failed
echo [FAIL] the aqtinstall tarball does not match the pinned sha256 %AQT_SHA256% (rc=%HRC%) 1>&2
exit /b 9
:pip_failed
echo [FAIL] pip install of the pinned aqtinstall source failed (rc=%PRC%) 1>&2
exit /b 4
:no_aqt
echo [FAIL] aqt.exe is missing after pip install: "%AQT%" 1>&2
exit /b 5
:aqt_failed
echo [FAIL] aqt install-qt failed (rc=%ARC%); nothing was stamped 1>&2
exit /b 6
:verify_failed
echo [FAIL] the freshly installed Qt did not pass tools\verify_qt.py (rc=%SRC%); no stamp was written 1>&2
exit /b 7
