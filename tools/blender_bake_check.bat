@echo off
rem Ticket 06 end-to-end acceptance harness: headless Blender + mmd_tools dump of bone world matrices.
rem ASCII only + CRLF (cmd.exe breaks on LF / UTF-8 comments).
rem   tools\blender_bake_check.bat <pmx> <vmd> <out.jsonl> [start] [end] [scale]
rem   (no VMD:  tools\blender_bake_check.bat <pmx> rest <out.jsonl> [start] [end] [scale])
setlocal
set "BLENDER=D:\Koracan\Blender\Blender\blender-5.2.1-windows-x64\blender.exe"
set "PY=%~dp0blender_dump_bones.py"
if not exist "%BLENDER%" goto :no_blender
if "%~1"=="" goto :usage
if "%~2"=="" goto :usage
if "%~3"=="" goto :usage
set "PMX=%~1"
set "VMD=%~2"
set "OUT=%~3"
set "START=%~4"
set "END=%~5"
set "SCALE=%~6"
if "%START%"=="" set "START=0"
if "%END%"=="" set "END=0"
if "%SCALE%"=="" set "SCALE=0.08"
if /I "%VMD%"=="rest" goto :rest
"%BLENDER%" --background --python "%PY%" -- --pmx "%PMX%" --vmd "%VMD%" --out "%OUT%" --start %START% --end %END% --scale %SCALE%
exit /b %ERRORLEVEL%
:rest
"%BLENDER%" --background --python "%PY%" -- --pmx "%PMX%" --out "%OUT%" --start 0 --end 0 --scale %SCALE%
exit /b %ERRORLEVEL%
:usage
echo [FAIL] usage: blender_bake_check.bat ^<pmx^> ^<vmd^|rest^> ^<out.jsonl^> [start] [end] [scale] 1>&2
exit /b 2
:no_blender
echo [FAIL] blender not found: "%BLENDER%" 1>&2
exit /b 1
