@echo off
rem Ticket 10 offline acceptance harness: headless Blender + mmd_tools loads the UNMODIFIED PMX and the
rem collapsed VMD, and must reproduce MikuMikuDream's own per frame dump (bone world matrices).
rem NEW FILE (ticket 10): tools\blender_dump_bones.py + tools\compare_bake_blender.py are used UNMODIFIED.
rem   tools\blender_motion_check.bat <pmx> <vmd> [start] [end] [scale] [tol] [exclude-bone-regex]
rem rc=0 all samples within tol | rc=1 over tolerance | rc=2 usage | rc=3 a step failed | rc=4 environment missing
rem
rem The REST reference dumps use THE SAME VMD at frame 0 on both sides, so the S = W(f)*W(rest)^-1 baseline
rem sees the same model-built-in-IK state on both sides (with a product whose IK is off from frame 0 that is
rem the pure FK rest pose; a flat rest dump would let mmd_tools solve the model's own IK with Blender's solver
rem instead of MMD's and poison S with a control bone difference -- measured 1.07e-02, see the ticket 10 report).
setlocal
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
rem $MMDM_BLENDER_EXE (explicit input) wins; the pinned path below is only this machine's fallback,
rem so the manual channel and the automated replay criterion take the same input.
if not defined MMDM_BLENDER_EXE set "MMDM_BLENDER_EXE=D:\Koracan\Blender\Blender\blender-5.2.1-windows-x64\blender.exe"
set "BLENDER=%MMDM_BLENDER_EXE%"
if not defined MMDM_PYTHON_ROOT set "MMDM_PYTHON_ROOT=C:\Users\korac\AppData\Local\Programs\Python\Python314"
set "PY=%MMDM_PYTHON_ROOT%\python.exe"
set "MMDM=%ROOT%\build\mmdm.exe"
set "WORK=%ROOT%\build\blender-motion-check"
set "DUMPER=%ROOT%\tools\blender_dump_bones.py"
set "COMPARE=%ROOT%\tools\compare_bake_blender.py"
if "%~1"=="" goto :usage
if "%~2"=="" goto :usage
if not exist "%BLENDER%" goto :no_blender
if not exist "%PY%" goto :no_python
if not exist "%MMDM%" goto :no_mmdm
set "PMX=%~1"
set "VMD=%~2"
set "START=%~3"
set "END=%~4"
set "SCALE=%~5"
set "TOL=%~6"
set "EXCLUDE=%~7"
if "%START%"=="" set "START=0"
if "%END%"=="" set "END=30"
if "%SCALE%"=="" set "SCALE=0.08"
if "%TOL%"=="" set "TOL=1e-4"
if not exist "%WORK%" mkdir "%WORK%"
set "EXCLUDE_ARGS="
if not "%EXCLUDE%"=="" set "EXCLUDE_ARGS=--exclude-bone %EXCLUDE%"

echo [INFO] ours: dump_bones rest (frame 0 of the same VMD) + pose
"%MMDM%" dump_bones --model "%PMX%" --motion "%VMD%" --start 0 --end 0 --output "%WORK%\ours-rest.jsonl" --format json
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :failed
"%MMDM%" dump_bones --model "%PMX%" --motion "%VMD%" --start %START% --end %END% --output "%WORK%\ours-pose.jsonl" --format json
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :failed

echo [INFO] blender + mmd_tools: dump_bone world matrices (rest + pose)
"%BLENDER%" --background --python "%DUMPER%" -- --pmx "%PMX%" --vmd "%VMD%" --out "%WORK%\blender-rest.jsonl" --start 0 --end 0 --scale %SCALE%
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :failed
"%BLENDER%" --background --python "%DUMPER%" -- --pmx "%PMX%" --vmd "%VMD%" --out "%WORK%\blender-pose.jsonl" --start %START% --end %END% --scale %SCALE%
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :failed

rem NOTE: no '->' on purpose: cmd treats an unescaped '>' as a REDIRECTION, so an arrow here would
rem       write the file named by the next word into the CALLER's directory and print NOTHING
rem       (that bug shipped once; tests/test_10_whole_motion_fold.py HarnessBatchHygieneTest pins it).
echo [INFO] compare (world matrices to deformation matrices, tolerance %TOL%)
"%PY%" "%COMPARE%" --ours-rest "%WORK%\ours-rest.jsonl" --ours-pose "%WORK%\ours-pose.jsonl" --blender-rest "%WORK%\blender-rest.jsonl" --blender-pose "%WORK%\blender-pose.jsonl" --tol %TOL% --scale %SCALE% %EXCLUDE_ARGS%
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :failed
echo [OK] blender + mmd_tools reproduces the mmdm dump of %VMD% (%START..%END)
exit /b 0

:usage
echo [FAIL] usage: blender_motion_check.bat ^<pmx^> ^<vmd^> [start] [end] [scale] [tol] [exclude-bone-regex] 1>&2
exit /b 2
:no_blender
echo [FAIL] blender not found: "%BLENDER%" 1>&2
exit /b 4
:no_python
echo [FAIL] pinned CPython not found: "%PY%" (MMDM_PYTHON_ROOT=%MMDM_PYTHON_ROOT%) 1>&2
exit /b 4
:no_mmdm
echo [FAIL] mmdm.exe not found: "%MMDM%" (run cmd //c "tools\build.bat" first) 1>&2
exit /b 4
:failed
echo [FAIL] blender motion check failed (rc=%RC%); the lines above name the step and the numbers 1>&2
exit /b 3
