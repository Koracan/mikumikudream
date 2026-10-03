@echo off
rem One-command build: VS 18 vcvars64 + the cmake/ninja shipped inside VS (neither is on PATH).
rem %~dp0 locates the repo root, so this works from any worktree. ASCII only + CRLF: cmd.exe needs it.
rem
rem EXIT-CODE DISCIPLINE: if configure or build returns non-zero we must NEVER print [OK].
rem Measured trap (this repo, 2026-09): right after `"%CMAKE%" --build ...` cmd reported
rem %ERRORLEVEL% = -1 (not 2) for the LNK1104 failure, and `if errorlevel 1` means ">= 1",
rem so -1 passed the check, the STALE exe was still there, and the script printed [OK] + exit 0.
rem Therefore every step below: `call` cmake, capture %ERRORLEVEL% into a variable at once,
rem and compare with `if not "%RC%"=="0"`. Never use bare `if errorlevel 1` here.
rem
rem Environment overrides (for tests and non-standard installs; defaults below if unset):
rem   MMDM_VCVARS / MMDM_CMAKE / MMDM_NINJA / MMDM_PYTHON_ROOT
rem   MMDM_BUILD_DIR       - where the binaries go (default <repo>\build). tools\pack.bat uses it to
rem                          build the PORTABLE variant into its own directory, so the developer
rem                          build keeps its baked-home fallback (ticket 01) while the shipped exe
rem                          has no build-machine path at all (ticket 06).
rem   MMDM_PORTABLE_BUILD  - 1 = pass -DMMDM_PORTABLE_BUILD=ON (no baked MMDM_PYTHON_HOME)
rem   MMDM_GUI_OFF         - 1 = declare that THIS build is meant to have no GUI. A build dir whose
rem                          cache says the GUI was ON is refused when this run has no MMDM_QT_ROOT:
rem                          configure would drop the mmdm_gui target while the previous mmdm_gui.exe
rem                          stays on disk, and running that exe judges code that is not in this graph.
rem   MMDM_QT_AUTO         - 1 = when nobody gave MMDM_QT_ROOT, find Qt the way the .dsh addressing says
rem                          (the main checkout's copy is the first automatic candidate) and print which
rem                          one was taken. An explicit MMDM_QT_ROOT still wins, MMDM_GUI_OFF=1 still
rem                          means "no GUI this time", and finding nothing is NOT a failure: the GUI is
rem                          skipped and the build still returns 0. A resolver that is missing, crashes, or
rem                          exits 0 without printing a path IS refused (rc=9): that means the tools tree
rem                          is inconsistent, and silently shipping a GUI-less exe is what this knob prevents.
setlocal

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
if not defined MMDM_BUILD_DIR set "MMDM_BUILD_DIR=%ROOT%\build"
set "BUILD_DIR=%MMDM_BUILD_DIR%"
if not defined MMDM_PORTABLE_BUILD set "MMDM_PORTABLE_BUILD=OFF"
if not defined MMDM_GUI_OFF set "MMDM_GUI_OFF=0"
if not defined MMDM_VCVARS set "MMDM_VCVARS=C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat"
if not defined MMDM_CMAKE set "MMDM_CMAKE=C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe"
if not defined MMDM_NINJA set "MMDM_NINJA=C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe"
set "VCVARS=%MMDM_VCVARS%"
set "CMAKE=%MMDM_CMAKE%"
set "NINJA=%MMDM_NINJA%"

rem Embedded CPython prefix (plan section 4: the interpreter on PATH is a different patch version, and the
rem pin below only compares the SERIES, so any patch of that series -- including the one on PATH -- is accepted).
rem TICKET 02: this default is NOT "silently point at one machine's absolute path" any more.
rem The pinned series lives in EXACTLY one place: tools/verify_python_pin.py (PIN_SERIES).
rem The check below must pass BEFORE configure; cmake/mmdm_python.cmake repeats it during
rem configure and turns a mismatch into FATAL_ERROR, naming found vs expected vs path.
if not defined MMDM_PYTHON_ROOT set "MMDM_PYTHON_ROOT=C:\Users\korac\AppData\Local\Programs\Python\Python314"
if not defined MMDM_QT_ROOT set "MMDM_QT_ROOT="
set "PYTHON=%MMDM_PYTHON_ROOT%\python.exe"
set "PYTHON_PIN_CHECK=%ROOT%\tools\verify_python_pin.py"
set "GUI_GUARD=%ROOT%\tools\gui_cache_guard.py"

if not exist "%VCVARS%" goto :no_vcvars
if not exist "%CMAKE%" goto :no_cmake
if not exist "%NINJA%" goto :no_cmake
if not exist "%PYTHON%" goto :no_python
if not exist "%PYTHON_PIN_CHECK%" goto :no_python_check
if not exist "%GUI_GUARD%" goto :no_gui_guard

call "%VCVARS%" >nul
rem vcvars64.bat may leave a non-zero errorlevel behind; check the compiler instead.
where cl.exe >nul 2>nul
set "CL_RC=%ERRORLEVEL%"
if not "%CL_RC%"=="0" goto :no_vcvars

rem TICKET 02: pin the embedded CPython (TICKET 02 acceptance: a wrong pin must be RED, by name).
echo [INFO] embedded CPython pin check: %PYTHON%
"%PYTHON%" "%PYTHON_PIN_CHECK%" --root "%MMDM_PYTHON_ROOT%"
set "PIN_RC=%ERRORLEVEL%"
if not "%PIN_RC%"=="0" goto :python_pin_failed

rem MMDM_QT_AUTO=1: a fresh worktree has no .dsh (it is gitignored) and Qt exists machine-wide only in
rem the main checkout, so exporting MMDM_QT_ROOT once per worktree is the step that gets forgotten. Look it
rem up here -- before the guard below decides whether this build dir may drop its GUI. The candidate order
rem and the version/arch pin live in exactly one place: tools\verify_qt.py --print-auto-root.
if defined MMDM_QT_ROOT goto :auto_qt_done
if "%MMDM_GUI_OFF%"=="1" goto :auto_qt_done
if not "%MMDM_QT_AUTO%"=="1" goto :auto_qt_done
rem call/exit code: :auto_qt_root returns 0 (found it, or there is no Qt at all) or 9 (it refused to guess).
call :auto_qt_root
set "AUTO_RC=%ERRORLEVEL%"
if not "%AUTO_RC%"=="0" goto :auto_qt_refused
:auto_qt_done

rem GUI switch: build dirs that were configured WITH Qt must not be reconfigured into a GUI-less one by
rem accident -- the previous mmdm_gui.exe would stay on disk while mmdm_gui stops being a target.
"%PYTHON%" "%GUI_GUARD%" --build-dir "%BUILD_DIR%" --qt-root "%MMDM_QT_ROOT%" --gui-off "%MMDM_GUI_OFF%"
set "GUARD_RC=%ERRORLEVEL%"
if "%GUARD_RC%"=="3" goto :gui_would_be_dropped
if not "%GUARD_RC%"=="0" goto :gui_guard_failed

echo [INFO] configure %ROOT% -^> %BUILD_DIR%
call "%CMAKE%" -S "%ROOT%" -B "%BUILD_DIR%" -G Ninja -DCMAKE_MAKE_PROGRAM="%NINJA%" -DCMAKE_BUILD_TYPE=Release -DPython3_ROOT_DIR="%MMDM_PYTHON_ROOT%" -DMMDM_PYTHON_ROOT="%MMDM_PYTHON_ROOT%" -DMMDM_QT_ROOT="%MMDM_QT_ROOT%" -DMMDM_PORTABLE_BUILD="%MMDM_PORTABLE_BUILD%" %*
set "CONFIGURE_RC=%ERRORLEVEL%"
if not "%CONFIGURE_RC%"=="0" goto :configure_failed

echo [INFO] build
call "%CMAKE%" --build "%BUILD_DIR%"
set "BUILD_RC=%ERRORLEVEL%"
if not "%BUILD_RC%"=="0" goto :build_failed

if not exist "%BUILD_DIR%\mmdm.exe" goto :no_exe
echo [OK] %BUILD_DIR%\mmdm.exe
exit /b 0

:no_vcvars
echo [FAIL] vcvars64.bat did not put cl.exe on PATH (rc=%CL_RC%): "%VCVARS%" 1>&2
exit /b 1
:no_cmake
echo [FAIL] the cmake/ninja shipped with VS were not found: "%CMAKE%" / "%NINJA%" 1>&2
exit /b 1
:no_python
echo [FAIL] the pinned CPython was not found: "%PYTHON%" (MMDM_PYTHON_ROOT=%MMDM_PYTHON_ROOT%); tools\verify_python_pin.py pins the major.minor series 1>&2
exit /b 5
:no_python_check
echo [FAIL] the CPython pin checker is missing: "%PYTHON_PIN_CHECK%"; refusing to build without checking the embedded interpreter 1>&2
exit /b 5
:python_pin_failed
echo [FAIL] embedded CPython pin check failed (rc=%PIN_RC%): "%MMDM_PYTHON_ROOT%" is not of the pinned series; tools\verify_python_pin.py names found version, pinned series and the path it checked 1>&2
exit /b 6
:no_gui_guard
echo [FAIL] the GUI switch guard is missing: "%GUI_GUARD%"; refusing to configure without comparing the build dir's cache 1>&2
exit /b 5
:gui_would_be_dropped
echo [FAIL] this run has no MMDM_QT_ROOT, so configure would turn the GUI OFF, but "%BUILD_DIR%\CMakeCache.txt" says the GUI is ON -- the cache was NOT touched 1>&2
echo [FAIL] either give MMDM_QT_ROOT (the Qt install root), or declare a GUI-less build on purpose: set MMDM_GUI_OFF=1 1>&2
exit /b 7
:gui_guard_failed
echo [FAIL] the GUI switch guard failed (rc=%GUARD_RC%): "%GUI_GUARD%" 1>&2
exit /b 8
:configure_failed
echo [FAIL] cmake configure failed (rc=%CONFIGURE_RC%); no build was attempted 1>&2
exit /b 2
:build_failed
echo [FAIL] build failed (cmake --build rc=%BUILD_RC%); %BUILD_DIR%\mmdm.exe was NOT rebuilt, do not trust a stale exe 1>&2
exit /b 3
:no_exe
echo [FAIL] build finished but %BUILD_DIR%\mmdm.exe is missing 1>&2
exit /b 4

rem ---- MMDM_QT_AUTO=1: the automatic candidate order, asked of its only implementation ----------------
rem The answer is read from a FILE, not from for /f over a command, because two measured cmd traps stand in
rem the way: (1) for /f cannot run a command whose exe and script are both quoted -- it silently produces no
rem output at all, so a wrong guess here looks exactly like "no Qt installed"; (2) an AutoRun entry such as
rem "chcp 65001" (HKLM\Software\Microsoft\Command Processor) prints one line into every captured command,
rem and that line would land in MMDM_QT_ROOT as if it were a path.
rem The resolver's exit codes: 0 = it printed the root, 3 = no candidate holds a Qt install. 3 is NOT an
rem error (a clean clone has no Qt, and a GUI-less build is legal): keep the resolver's own candidate list
rem on stderr and carry on without a GUI. Every other outcome -- resolver missing, crashed, or exiting 0
rem with nothing printed -- is refused by name: handing back a GUI-less exe for a tree whose tools are
rem inconsistent is the exact failure this knob exists to prevent.
:auto_qt_root
set "QT_RESOLVER=%ROOT%\tools\verify_qt.py"
if not exist "%QT_RESOLVER%" goto :auto_qt_broken_missing
set "QT_PROBE=%TEMP%\mmdm_qt_auto_root_%RANDOM%.txt"
"%PYTHON%" "%QT_RESOLVER%" --print-auto-root > "%QT_PROBE%"
set "QT_RC=%ERRORLEVEL%"
if "%QT_RC%"=="3" goto :auto_qt_none
if not "%QT_RC%"=="0" goto :auto_qt_broken_rc
for /f "usebackq delims=" %%R in ("%QT_PROBE%") do set "MMDM_QT_ROOT=%%R"
del "%QT_PROBE%" >nul 2>nul
if not defined MMDM_QT_ROOT goto :auto_qt_broken_empty
echo [INFO] MMDM_QT_AUTO=1: Qt found automatically = %MMDM_QT_ROOT%
exit /b 0
:auto_qt_none
del "%QT_PROBE%" >nul 2>nul
echo [INFO] MMDM_QT_AUTO=1: no automatic candidate holds a Qt install (the resolver listed them above), so this build has no GUI
exit /b 0
:auto_qt_broken_missing
echo [FAIL] MMDM_QT_AUTO=1 but the automatic Qt resolver is missing: "%QT_RESOLVER%" 1>&2
goto :auto_qt_refuse_how
:auto_qt_broken_rc
del "%QT_PROBE%" >nul 2>nul
echo [FAIL] MMDM_QT_AUTO=1 but the automatic Qt resolver failed (rc=%QT_RC%): "%QT_RESOLVER%" 1>&2
goto :auto_qt_refuse_how
:auto_qt_broken_empty
del "%QT_PROBE%" >nul 2>nul
echo [FAIL] MMDM_QT_AUTO=1 but the automatic Qt resolver exited 0 and printed no path: "%QT_RESOLVER%" 1>&2
:auto_qt_refuse_how
echo [FAIL] refusing to guess: give MMDM_QT_ROOT (the Qt install root), or declare a GUI-less build on purpose: set MMDM_GUI_OFF=1 1>&2
exit /b 9

:auto_qt_refused
echo [FAIL] the automatic Qt lookup refused to guess (rc=%AUTO_RC%); configure was NOT run 1>&2
exit /b %AUTO_RC%
