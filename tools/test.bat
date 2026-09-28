@echo off
rem Build + run all tests. The only test seam is the CLI: tests/run_all.py globs tests/test_*.py.
setlocal

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
rem TICKET 02: PY is derived from the SAME pinned prefix as build.bat (MMDM_PYTHON_ROOT), and the
rem pinned version is checked right here before anything runs. It is NOT an unchecked absolute path
rem any more; tools/verify_python_pin.py is the ONE source of the version (PIN_VERSION).
if not defined MMDM_PYTHON_ROOT set "MMDM_PYTHON_ROOT=C:\Users\korac\AppData\Local\Programs\Python\Python314"
set "PY=%MMDM_PYTHON_ROOT%\python.exe"
set "PYTHON_PIN_CHECK=%ROOT%\tools\verify_python_pin.py"

if not exist "%PY%" goto :no_python
if not exist "%PYTHON_PIN_CHECK%" goto :no_python_check

echo [INFO] embedded CPython pin check: %PY%
"%PY%" "%PYTHON_PIN_CHECK%" --root "%MMDM_PYTHON_ROOT%"
set "PIN_RC=%ERRORLEVEL%"
if not "%PIN_RC%"=="0" goto :python_pin_failed

rem 和 build.bat 同一套纪律：call 之后**立刻**把 %ERRORLEVEL% 存进变量再比。
rem 裸 `if errorlevel 1` 在这里也会漏判：build 失败时 cmd 给的可能是 -1（E5 实测），而它是「>= 1」。
call "%~dp0build.bat" %*
set "BRC=%ERRORLEVEL%"
if not "%BRC%"=="0" goto :build_failed

echo [INFO] run tests
"%PY%" "%ROOT%\tests\run_all.py" --mmdm "%ROOT%\build\mmdm.exe" %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :tests_failed
echo [OK] tests
exit /b 0

:no_python
echo [FAIL] python not found: "%PY%" (MMDM_PYTHON_ROOT=%MMDM_PYTHON_ROOT%) 1>&2
exit /b 1
:no_python_check
echo [FAIL] the CPython pin checker is missing: "%PYTHON_PIN_CHECK%"; refusing to run tests without checking the interpreter 1>&2
exit /b 5
:python_pin_failed
echo [FAIL] embedded CPython pin check failed (rc=%PIN_RC%): "%MMDM_PYTHON_ROOT%" is not the pinned interpreter; the [FAIL] line above names found vs expected 1>&2
exit /b 4
:build_failed
echo [FAIL] build failed (rc=%BRC%), tests were not run 1>&2
exit /b 2
:tests_failed
echo [FAIL] tests failed (exit %RC%) 1>&2
exit /b 3
