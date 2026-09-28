@echo off
rem Ticket 11's runnable example: convert, retarget, bake, export -- through the CLI and the Python API.
rem ASCII only + CRLF: cmd.exe needs it (tools/build.bat has the same note).
rem No cmd metacharacters on any line below, not even inside rem: cmd still treats a redirection
rem operator in a rem line as a redirection and swallows the text (the trap ticket 10 measured in
rem tools/blender_motion_check.bat, where an arrow ate the compare banner and left a stray file).
rem Options are the script options, e.g. --out-dir build/fk-ik-edit-pipeline --model assets/fixtures/single-leg-ik.pmx
rem See docs/build/fk-ik-edit-pipeline.md.
rem
rem The exit code IS the step number: 1..4 means step N failed, 5 means this wrapper could not find
rem build/mmdm.exe, 2 means argparse rejected the arguments.
setlocal
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "MMDM=%ROOT%\build\mmdm.exe"
if not exist "%MMDM%" goto :no_exe
"%MMDM%" -b --python "%ROOT%\tools\fk_ik_edit_pipeline.py" -- %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :step_failed
echo [OK] fk_ik_edit_pipeline.bat
exit /b 0

:no_exe
echo [FAIL] build/mmdm.exe is missing; run cmd //c "tools\build.bat" first 1>&2
exit /b 5

:step_failed
echo [FAIL] fk_ik_edit_pipeline.bat: the example exited %RC%, and 1..4 is the step that failed 1>&2
exit /b %RC%
