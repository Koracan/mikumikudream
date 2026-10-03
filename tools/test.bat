@echo off
rem Build + run all tests. The only test seam is the CLI: tests/run_all.py globs tests/test_*.py.
rem
rem ARGUMENT SPLIT (the one and only rule, implemented once below in :scan_args): runner arguments
rem and build arguments are never mixed in one command line.
rem   * command line WITH runner arguments (--tier V / --jobs N / -j N / --pattern V / --mmdm V /
rem     --verbose / --allow-stale-binary / --list) -> the whole line goes to tests\run_all.py and
rem     tools\build.bat runs with no arguments;
rem   * command line WITHOUT runner arguments -> the whole line is handed to tools\build.bat
rem     untouched (that is where -D... goes: build.bat appends it to the cmake configure line) and
rem     the runner runs at its default tier;
rem   * both kinds in one line -> [FAIL] + exit 6, naming the two steps to run instead.
rem Why this is not a per-argument filter: cmd splits a batch argument at '=' and quotes do not
rem help (measured: -DABC=ON arrives as %1=-DABC, %2=ON), so a rebuilt argument list can never
rem carry -DNAME=VALUE to cmake -- only the untouched %* can. One lossless path beats routing a
rem mixture, and a mixture is refused by name instead of dying inside cmake.
rem -h / --help / /? print this rule and neither build nor run.
rem EXIT CODES: 0 ok / 1 no python / 2 build failed / 3 tests failed / 4 python pin mismatch /
rem             5 no pin checker / 6 runner and build arguments in one command line.
setlocal

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
rem %0 is shifted along by every `shift` below, so %~dp0 is captured before the argument scan.
set "TOOLS=%~dp0"
rem TICKET 02: PY is derived from the SAME pinned prefix as build.bat (MMDM_PYTHON_ROOT), and the
rem pinned series is checked right here before anything runs. It is NOT an unchecked absolute path
rem any more; tools/verify_python_pin.py is the ONE source of the series (PIN_SERIES).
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
rem ---- ARGUMENT SPLIT: scan for runner flags (a flag's value is skipped), then route the line ----
set "RUNNER_ARGS=%*"
set "SAW_RUNNER="
set "SAW_BUILD="
:scan_args
if "%~1"=="" goto :args_scanned
if /i "%~1"=="--tier" goto :scan_value
if /i "%~1"=="-j" goto :scan_value
if /i "%~1"=="--jobs" goto :scan_value
if /i "%~1"=="--pattern" goto :scan_value
if /i "%~1"=="--mmdm" goto :scan_value
if /i "%~1"=="--verbose" goto :scan_flag
if /i "%~1"=="--allow-stale-binary" goto :scan_flag
if /i "%~1"=="--list" goto :scan_flag
if /i "%~1"=="-h" goto :args_usage
if /i "%~1"=="--help" goto :args_usage
if /i "%~1"=="/?" goto :args_usage
set "SAW_BUILD=1"
shift
goto :scan_args
:scan_value
set "SAW_RUNNER=1"
if "%~2"=="" goto :runner_value_missing
shift
shift
goto :scan_args
:scan_flag
set "SAW_RUNNER=1"
shift
goto :scan_args
:args_scanned
if defined SAW_RUNNER if defined SAW_BUILD goto :mixed_arguments
if defined SAW_RUNNER goto :build_no_args
call "%TOOLS%build.bat" %*
set "BRC=%ERRORLEVEL%"
if not "%BRC%"=="0" goto :build_failed
set "RUNNER_ARGS="
goto :run_tests
:build_no_args
call "%TOOLS%build.bat"
set "BRC=%ERRORLEVEL%"
if not "%BRC%"=="0" goto :build_failed
:run_tests
echo [INFO] run tests
"%PY%" "%ROOT%\tests\run_all.py" --mmdm "%ROOT%\build\mmdm.exe" %RUNNER_ARGS%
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
echo [FAIL] embedded CPython pin check failed (rc=%PIN_RC%): "%MMDM_PYTHON_ROOT%" is not of the pinned series; the [FAIL] line above names found version and pinned series 1>&2
exit /b 4
:runner_value_missing
echo [FAIL] %~1 takes a value: the runner arguments --tier / --jobs / -j / --pattern / --mmdm are split into two tokens ("--flag value") 1>&2
exit /b 6
:mixed_arguments
echo [FAIL] runner arguments and tools\build.bat arguments in one command line; cmd splits a batch argument at '=' so the build side can only be forwarded untouched -- run the two steps separately 1>&2
echo [FAIL]   build first:  cmd /c "tools\build.bat" -DNAME=VALUE 1>&2
echo [FAIL]   tests after:  cmd /c "tools\test.bat" --tier full 1>&2
exit /b 6
:args_usage
echo usage: tools\test.bat [runner argument]...    (runner arguments and build arguments are not mixed)
echo   with runner arguments: --tier fast^|full  --jobs N^|-j N  --pattern GLOB  --mmdm EXE  --verbose  --allow-stale-binary  --list
echo     the whole line goes to tests\run_all.py; tools\build.bat runs with no arguments
echo   without any runner argument: the whole line goes to tools\build.bat untouched (cmake configure arguments, e.g. -DNAME=VALUE)
echo   no argument = build + fast tier; --tier full = the full tier (release / wrap-up); -h^|--help^|/? = this text
exit /b 0
:build_failed
echo [FAIL] build failed (rc=%BRC%), tests were not run 1>&2
exit /b 2
:tests_failed
echo [FAIL] tests failed (exit %RC%) 1>&2
exit /b 3
