@echo off
rem Build + run all tests. The only test seam is the CLI: tests/run_all.py globs tests/test_*.py.
setlocal

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "PY=C:\Users\korac\AppData\Local\Programs\Python\Python314\python.exe"

if not exist "%PY%" goto :no_python

call "%~dp0build.bat" %*
if errorlevel 1 goto :build_failed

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
echo [FAIL] build failed, tests were not run 1>&2
exit /b 2
:tests_failed
echo [FAIL] tests failed (exit %RC%) 1>&2
exit /b 3
