@echo off
rem Ticket 07 offline acceptance: import our .abc in headless Blender and compare
rem per-frame vertices against the expected JSON written by the abc_selftest operator.
rem
rem Not part of tools\test.bat: Blender is an external tool (plan section 7 says the CI
rem seam is the CLI only). Run this by hand:
rem   cmd /c tools\blender_abc_check.bat [tol]
rem   cmd /c tools\blender_abc_check.bat 1e-5 "<abc>" "<expected.json>" "<report.json>"
rem ASCII only + CRLF: cmd.exe chokes on LF / UTF-8 comments.
setlocal
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "BLENDER=D:\Koracan\Blender\Blender\blender-5.2.1-windows-x64\blender.exe"
set "MMDM=%ROOT%\build\mmdm.exe"
set "SCRIPT=%ROOT%\tests\blender\abc_check.py"
set "OUTDIR=%ROOT%\build\test-tmp\abc-blender"

set "TOL=%~1"
if "%TOL%"=="" set "TOL=1e-5"
set "ABC=%~2"
set "EXPECTED=%~3"
set "REPORT=%~4"
if "%ABC%"=="" set "ABC=%OUTDIR%\selftest.abc"
if "%EXPECTED%"=="" set "EXPECTED=%OUTDIR%\expected.json"
if "%REPORT%"=="" set "REPORT=%OUTDIR%\blender_report.json"

if not exist "%BLENDER%" goto :no_blender
if not exist "%SCRIPT%" goto :no_script
if not exist "%OUTDIR%" mkdir "%OUTDIR%"

if not exist "%ABC%" goto :run_selftest
if not exist "%EXPECTED%" goto :run_selftest
echo [INFO] reusing "%ABC%"
goto :run_blender
:run_selftest
if not exist "%MMDM%" goto :no_mmdm
echo [INFO] "%MMDM%" abc_selftest --output "%ABC%" --expected-file "%EXPECTED%"
"%MMDM%" abc_selftest --output "%ABC%" --expected-file "%EXPECTED%"
if errorlevel 1 goto :selftest_failed

:run_blender
echo [INFO] blender --background --python-exit-code 3 --python "%SCRIPT%"
"%BLENDER%" --background --python-exit-code 3 --python "%SCRIPT%" -- --abc "%ABC%" --expected "%EXPECTED%" --report "%REPORT%" --tol %TOL%
if errorlevel 1 goto :check_failed
echo [OK] blender abc round-trip: "%ABC%"
exit /b 0

:no_blender
echo [FAIL] blender not found: "%BLENDER%" 1>&2
exit /b 1
:no_script
echo [FAIL] check script not found: "%SCRIPT%" 1>&2
exit /b 1
:no_mmdm
echo [FAIL] mmdm not found: "%MMDM%" (run tools\build.bat first) 1>&2
exit /b 1
:selftest_failed
echo [FAIL] abc_selftest failed 1>&2
exit /b 2
:check_failed
echo [FAIL] blender abc check failed 1>&2
exit /b 3
