@echo off
rem One command: build the PORTABLE variant of both exes and produce the portable .zip.
rem Tickets 06/07/08. Everything else (what goes in, what is judged) lives in tools\pack_portable.py.
rem
rem WHY A SEPARATE BUILD DIRECTORY:
rem   the developer build (tools\build.bat, build\) keeps its baked-home fallback (ticket 01) --
rem   that fallback IS a build-machine absolute path. The shipped exe must not contain one
rem   (user story 13), so the package is built from build\portable-build\ where MMDM_PYTHON_HOME is
rem   compiled in as an EMPTY string and the expected ABI comes from the pin instead (MMDM_PYTHON_ABI).
rem   Both exes are built there with MMDM_PORTABLE_BUILD=ON; build.bat does the work.
rem
rem EXIT-CODE DISCIPLINE: same rule as build.bat -- capture %ERRORLEVEL% into a variable at once,
rem never a bare 'if errorlevel 1' (cmd reports -1 for some failures and that is ">= 1").
rem
rem Env overrides:
rem   MMDM_PYTHON_ROOT  - the pinned interpreter (the one on PATH is a different patch version, which the pin check refuses)
rem   MMDM_QT_ROOT      - the Qt install root (needed for the GUI; without it mmdm_gui.exe is not built)
rem   MMDM_PACK_EXE_DIR - where the portable exes come from (default <repo>\build\portable-build)
setlocal

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
if not defined MMDM_PYTHON_ROOT set "MMDM_PYTHON_ROOT=C:\Users\korac\AppData\Local\Programs\Python\Python314"
if not defined MMDM_PACK_EXE_DIR set "MMDM_PACK_EXE_DIR=%ROOT%\build\portable-build"
set "PY=%MMDM_PYTHON_ROOT%\python.exe"
set "PYTHON_PIN_CHECK=%ROOT%\tools\verify_python_pin.py"
set "PACKER=%ROOT%\tools\pack_portable.py"
set "BUILD_ONLY=0"
if /i "%~1"=="--build-only" set "BUILD_ONLY=1"

if not exist "%PY%" goto :no_python
if not exist "%PYTHON_PIN_CHECK%" goto :no_python_check
if not exist "%PACKER%" goto :no_packer

echo [INFO] embedded CPython pin check: %PY%
"%PY%" "%PYTHON_PIN_CHECK%" --root "%MMDM_PYTHON_ROOT%"
set "PIN_RC=%ERRORLEVEL%"
if not "%PIN_RC%"=="0" goto :python_pin_failed

rem ---- the portable build (into its own directory) ----
set "MMDM_BUILD_DIR=%MMDM_PACK_EXE_DIR%"
set "MMDM_PORTABLE_BUILD=ON"
echo [INFO] portable build into %MMDM_BUILD_DIR% (MMDM_PORTABLE_BUILD=ON)
call "%~dp0build.bat"
set "BRC=%ERRORLEVEL%"
if not "%BRC%"=="0" goto :build_failed
if "%BUILD_ONLY%"=="1" goto :ok

rem ---- assemble + judge + zip ----
echo [INFO] pack
"%PY%" "%PACKER%" --exe-dir "%MMDM_PACK_EXE_DIR%"
set "PRC=%ERRORLEVEL%"
if not "%PRC%"=="0" goto :pack_failed
echo [OK] portable package
exit /b 0

:ok
echo [OK] portable build only
exit /b 0

:no_python
echo [FAIL] python not found: "%PY%" (set MMDM_PYTHON_ROOT to the real interpreter) 1>&2
exit /b 1
:no_python_check
echo [FAIL] the CPython pin checker is missing: "%PYTHON_PIN_CHECK%" 1>&2
exit /b 5
:no_packer
echo [FAIL] the packaging script is missing: "%PACKER%" 1>&2
exit /b 5
:python_pin_failed
echo [FAIL] embedded CPython pin check failed (rc=%PIN_RC%); the [FAIL] line above names found vs expected 1>&2
exit /b 6
:build_failed
echo [FAIL] the portable build failed (rc=%BRC%); nothing was packed -- do not trust an older zip 1>&2
exit /b 2
:pack_failed
echo [FAIL] packaging failed (rc=%PRC%); the [FAIL] lines above name what was wrong. A failing judge
echo [FAIL] means NO zip is produced (a broken package is worse than no package). 1>&2
exit /b 3
