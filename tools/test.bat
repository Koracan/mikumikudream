@echo off
rem Build + run all tests. The only test seam is the CLI: tests/run_all.py globs tests/test_*.py.
setlocal

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "PY=C:\Users\korac\AppData\Local\Programs\Python\Python314\python.exe"

if not exist "%PY%" goto :no_python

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
echo [FAIL] python not found: "%PY%" 1>&2
exit /b 1
:build_failed
echo [FAIL] build failed (rc=%BRC%), tests were not run 1>&2
exit /b 2
:tests_failed
echo [FAIL] tests failed (exit %RC%) 1>&2
exit /b 3
