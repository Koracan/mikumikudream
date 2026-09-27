@echo off
rem Ticket 07 offline acceptance: import our .abc in headless Blender and compare
rem per-frame vertices against the expected JSON written by abc_selftest / export_abc.
rem
rem Not part of tools\test.bat: Blender is an external tool (plan section 7 says the CI
rem seam is the CLI only). Run this by hand:
rem   cmd /c tools\blender_abc_check.bat [tol]                       -> abc_selftest synthetic case
rem   cmd /c tools\blender_abc_check.bat [tol] "<abc>" "<expected.json>" "<report.json>" [fps]
rem   cmd /c tools\blender_abc_check.bat cases                       -> full ticket 07 acceptance
rem                                                                     (t07a selftest/rest pose + t07b exports)
rem ASCII only + CRLF: cmd.exe chokes on LF / UTF-8 comments.
setlocal
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "BLENDER=D:\Koracan\Blender\Blender\blender-5.2.1-windows-x64\blender.exe"
set "MMDM=%ROOT%\build\mmdm.exe"
set "SCRIPT=%ROOT%\tests\blender\abc_check.py"
set "OUTDIR=%ROOT%\build\test-tmp\abc-blender"

if /I "%~1"=="cases" goto :cases

set "TOL=%~1"
if "%TOL%"=="" set "TOL=1e-5"
set "ABC=%~2"
set "EXPECTED=%~3"
set "REPORT=%~4"
set "FPS=%~5"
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
call :blender "%ABC%" "%EXPECTED%" "%REPORT%" "" "%FPS%"
if errorlevel 1 goto :check_failed
echo [OK] blender abc round-trip: "%ABC%"
exit /b 0

rem ---------------------------------------------------------------- ticket 07 acceptance
:cases
set "TOL=1e-5"
set "CASES_FAIL=0"
if not exist "%BLENDER%" goto :no_blender
if not exist "%SCRIPT%" goto :no_script
if not exist "%MMDM%" goto :no_mmdm
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
rem real-asset samples: they live in the MAIN repository (this is a git worktree), not in the worktree root.
set "GROUND=%ROOT%\.dsh\ground"
if not exist "%GROUND%\hutao\hutao.pmx" set "GROUND=%ROOT%\..\..\..\.dsh\ground"
if not exist "%GROUND%\hutao\hutao.pmx" set "GROUND=%ROOT%\..\..\.dsh\ground"
set "HUTAO=%GROUND%\hutao\hutao.pmx"
set "HUTAOVMD=%GROUND%\tok-baked-hutao.vmd"
set "FIX=%OUTDIR%\fixtures"

echo.
echo [CASE 1] abc_selftest synthetic mesh (t07a): frame range + loop order + outward winding
"%MMDM%" abc_selftest --output "%OUTDIR%\selftest.abc" --expected-file "%OUTDIR%\selftest.json"
if errorlevel 1 goto :case_export_failed
call :blender "%OUTDIR%\selftest.abc" "%OUTDIR%\selftest.json" "%OUTDIR%\report-selftest.json" "" ""
if errorlevel 1 set "CASES_FAIL=1"

echo.
echo [CASE 2] export_abc on the fixtures: chain-hang (5-body chain, --profile stable) and single-body-drop.
echo           fps comes from the manifest written by export_abc (timeline.fps), not from the ABC.
"%MMDM%" generate_fixtures --output-dir "%FIX%" >nul
if errorlevel 1 goto :case_export_failed
"%MMDM%" export_abc --model "%FIX%\chain-hang.pmx" --motion "%FIX%\chain-hang.vmd" --start 0 --end 10 --profile stable --substeps 2 --output "%OUTDIR%\chain-hang.abc" --expected-file "%OUTDIR%\chain-hang.json" --manifest "%OUTDIR%\chain-hang.manifest.json"
if errorlevel 1 goto :case_export_failed
call :blender "%OUTDIR%\chain-hang.abc" "%OUTDIR%\chain-hang.json" "%OUTDIR%\report-chain-hang.json" "%OUTDIR%\chain-hang.manifest.json" ""
if errorlevel 1 set "CASES_FAIL=1"
"%MMDM%" export_abc --model "%FIX%\single-body-drop.pmx" --motion "%FIX%\single-body-drop.vmd" --start 0 --end 10 --profile stable --substeps 2 --output "%OUTDIR%\single-body-drop.abc" --expected-file "%OUTDIR%\single-body-drop.json" --manifest "%OUTDIR%\single-body-drop.manifest.json"
if errorlevel 1 goto :case_export_failed
call :blender "%OUTDIR%\single-body-drop.abc" "%OUTDIR%\single-body-drop.json" "%OUTDIR%\report-single-body-drop.json" "%OUTDIR%\single-body-drop.manifest.json" ""
if errorlevel 1 set "CASES_FAIL=1"

if not exist "%HUTAO%" goto :no_hutao
echo.
echo [CASE 3] exporter on the real asset hutao.pmx: REST pose (single sample) -- carries the PMX per-vertex
echo           normals, so this is where the per-face winding check applies (expected ratio ~0.99)
"%MMDM%" export_abc --model "%HUTAO%" --output "%OUTDIR%\hutao-rest.abc" --expected-file "%OUTDIR%\hutao-rest.json" --manifest "%OUTDIR%\hutao-rest.manifest.json"
if errorlevel 1 goto :case_export_failed
call :blender "%OUTDIR%\hutao-rest.abc" "%OUTDIR%\hutao-rest.json" "%OUTDIR%\report-hutao-rest.json" "%OUTDIR%\hutao-rest.manifest.json" ""
if errorlevel 1 set "CASES_FAIL=1"

echo.
echo [CASE 4] real asset + real motion, frames 0..9 with physics: the Blender scene fps is set from
echo           manifest.timeline.fps (the ABC itself has no fps field) -- positions per frame,
echo           the winding check is skipped (asset normals are a rest-pose fact)
if not exist "%HUTAOVMD%" goto :no_hutao_vmd
"%MMDM%" export_abc --model "%HUTAO%" --motion "%HUTAOVMD%" --start 0 --end 9 --profile stable --substeps 2 --output "%OUTDIR%\hutao-anim.abc" --expected-file "%OUTDIR%\hutao-anim.json" --manifest "%OUTDIR%\hutao-anim.manifest.json"
if errorlevel 1 goto :case_export_failed
call :blender "%OUTDIR%\hutao-anim.abc" "%OUTDIR%\hutao-anim.json" "%OUTDIR%\report-hutao-anim.json" "%OUTDIR%\hutao-anim.manifest.json" ""
if errorlevel 1 set "CASES_FAIL=1"

echo.
echo [CASE 5] NEGATIVE CONTROL for the fps: the same animated ABC in a 24fps scene must FAIL
echo           (1/30 s samples only reach frames 0..7 out of 10, so the frame range and the sample
echo            alignment break -- the ABC carries no fps, manifest.json is the only source)
call :blender "%OUTDIR%\hutao-anim.abc" "%OUTDIR%\hutao-anim.json" "%OUTDIR%\report-hutao-anim-24fps.json" "%OUTDIR%\hutao-anim.manifest.json" "24"
if errorlevel 1 goto :neg_ok
echo [FAIL] the 24fps control unexpectedly PASSED -- the fps path is not really being exercised
set "CASES_FAIL=1"
goto :after_neg
:neg_ok
echo [OK] the 24fps control failed as expected (ABC carries no fps; manifest.json is the only source)
:after_neg
goto :cases_done

:no_hutao
echo [SKIP] real asset sample missing: "%HUTAO%" -- cases 3/4/5 are skipped (the samples are read-only and
echo        are not part of the repository; put them under .dsh/ground/ or set MMDM_GROUND)
goto :cases_done
:no_hutao_vmd
echo [SKIP] real motion sample missing: "%HUTAOVMD%" -- cases 4/5 are skipped
goto :cases_done

:cases_done
if "%CASES_FAIL%"=="1" goto :cases_failed
echo.
echo [OK] ticket 07 acceptance: all cases passed
exit /b 0

:case_export_failed
echo [FAIL] mmdm export/selftest failed 1>&2
exit /b 2
:cases_failed
echo [FAIL] ticket 07 acceptance: some cases failed 1>&2
exit /b 3

rem ---------------------------------------------------------------- helpers
:blender
rem %1 abc, %2 expected, %3 report, %4 manifest (may be ""), %5 fps override (may be ""; negative control)
if "%~4"=="" goto :blender_noman
if "%~5"=="" goto :blender_man_only
echo [INFO] blender ... --manifest "%~4" --fps %~5
"%BLENDER%" --background --python-exit-code 3 --python "%SCRIPT%" -- --abc "%~1" --expected "%~2" --report "%~3" --tol %TOL% --manifest "%~4" --fps %~5
exit /b %ERRORLEVEL%
:blender_man_only
echo [INFO] blender ... --manifest "%~4"
"%BLENDER%" --background --python-exit-code 3 --python "%SCRIPT%" -- --abc "%~1" --expected "%~2" --report "%~3" --tol %TOL% --manifest "%~4"
exit /b %ERRORLEVEL%
:blender_noman
if "%~5"=="" goto :blender_plain
echo [INFO] blender ... --fps %~5
"%BLENDER%" --background --python-exit-code 3 --python "%SCRIPT%" -- --abc "%~1" --expected "%~2" --report "%~3" --tol %TOL% --fps %~5
exit /b %ERRORLEVEL%
:blender_plain
echo [INFO] blender ...
"%BLENDER%" --background --python-exit-code 3 --python "%SCRIPT%" -- --abc "%~1" --expected "%~2" --report "%~3" --tol %TOL%
exit /b %ERRORLEVEL%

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
