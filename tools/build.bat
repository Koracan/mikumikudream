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

rem Embedded CPython prefix (plan section 4: the PATH python is a broken mise shim).
rem TICKET 02: this default is NOT "silently point at one machine's absolute path" any more.
rem The pinned version lives in EXACTLY one place: tools/verify_python_pin.py (PIN_VERSION).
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
echo [FAIL] the pinned CPython was not found: "%PYTHON%" (MMDM_PYTHON_ROOT=%MMDM_PYTHON_ROOT%); tools\verify_python_pin.py pins the exact patch version 1>&2
exit /b 5
:no_python_check
echo [FAIL] the CPython pin checker is missing: "%PYTHON_PIN_CHECK%"; refusing to build without checking the embedded interpreter 1>&2
exit /b 5
:python_pin_failed
echo [FAIL] embedded CPython pin check failed (rc=%PIN_RC%): "%MMDM_PYTHON_ROOT%" is not the pinned interpreter; tools\verify_python_pin.py names the pinned version and the path it checked 1>&2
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
