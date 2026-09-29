@echo off
rem Ticket 28: GUI window screenshot -- FOR EYEBALLING ONLY, not acceptance.
rem
rem Why this is not acceptance (see src/gui/screenshot.h and docs/build/qt-gui.md section 12):
rem pixel bytes depend on the Qt version / fonts / DPI / platform plugin, so a golden-PNG
rem comparison would be false-red across machines, and a check that goes false-red teaches
rem people to ignore red. The acceptance path stays --smoke-test.
rem
rem One implementation, two platforms -- no fork: the exe picks the plugin from QT_QPA_PLATFORM,
rem and main.cpp sets it to offscreen itself when it is empty:
rem   * default offscreen -- reproducible, unattended friendly. Qt renders the widget tree into
rem     a pixmap: no compositor / occlusion / scaling noise.
rem   * real window -- set QT_QPA_PLATFORM=windows before calling this script; a real window
rem     shows up briefly on a machine with a desktop session. Same grab code path.
rem
rem Product: %MMDM_SCREENSHOT_OUT% -- default <repo>\build\screenshots\mmdm_gui.png.
rem build\ is gitignored on purpose: never drop PNGs into the repo root.
rem
rem Exit codes: 0 = ok; 1 = mmdm_gui.exe missing; 2 = cannot create the output dir;
rem 3 = Qt not found -- all candidates listed; 4 = MMDM_QT_ROOT was set but has no bin;
rem otherwise = mmdm_gui.exe's own exit code, passed through unchanged -- 1 = the screenshot
rem failed, 2 = bad usage. Every non-zero path names the cause on stderr.
rem
rem TRAP, measured: inside a ( ) block never write a bare ) in echoed text. cmd ends the block
rem there and the rest of that line leaks to the top level: the 'mmdm_gui.exe not found' hint
rem block once mis-parsed and ran 'exit /b 1' even though the exe was right there.
setlocal

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "QT_VERSION=6.11.2"
set "QT_ARCH=msvc2022_64"
if not defined MMDM_GUI_EXE set "MMDM_GUI_EXE=%ROOT%\build\mmdm_gui.exe"
if not defined MMDM_SCREENSHOT_OUT set "MMDM_SCREENSHOT_OUT=%ROOT%\build\screenshots\mmdm_gui.png"

rem ---- Qt: $MMDM_QT_ROOT wins; when it is set it MUST have bin\ -- an explicitly given path
rem that is wrong is loud, never a silent fallback to another install. Otherwise, in order:
rem   <main>\.dsh\qt\<ver>\<arch>  -- the MAIN CHECKOUT (git rev-parse --git-common-dir, then ..):
rem                                 one Qt per machine, and a worktree may live OUTSIDE the repo,
rem                                 so a depth guess cannot find it
rem   <tree>\.dsh\qt\<ver>\<arch>  -- this tree
rem   <tree>\..\..\..\.dsh\qt\...  -- legacy depth guess (only when git gave nothing)
rem Order and paths are the ones tools/dsh_root.py uses (docs/agents/dsh-layout.md 0.2).
if defined MMDM_QT_ROOT goto :qt_explicit
set "QT_MAIN="
set "QT_COMMON="
for /f "delims=" %%I in ('git -C "%ROOT%" rev-parse --git-common-dir 2^>nul') do set "QT_COMMON=%%I"
if not defined QT_COMMON goto :qt_cands
if "%QT_COMMON:~1,1%"==":" (set "QT_COMMON_ABS=%QT_COMMON%") else (set "QT_COMMON_ABS=%ROOT%\%QT_COMMON%")
for %%I in ("%QT_COMMON_ABS%\..") do set "QT_MAIN=%%~fI"
:qt_cands
set "QT_CAND1=%ROOT%\.dsh\qt\%QT_VERSION%\%QT_ARCH%"
set "QT_CAND2=%ROOT%\..\..\..\.dsh\qt\%QT_VERSION%\%QT_ARCH%"
for %%I in ("%QT_CAND2%") do set "QT_CAND2=%%~fI"
if not defined QT_MAIN goto :qt_cand1
set "QT_CAND0=%QT_MAIN%\.dsh\qt\%QT_VERSION%\%QT_ARCH%"
if exist "%QT_CAND0%\bin\Qt6Core.dll" (
  set "MMDM_QT_ROOT=%QT_CAND0%"
  goto :qt_ready
)
:qt_cand1
if exist "%QT_CAND1%\bin\Qt6Core.dll" (
  set "MMDM_QT_ROOT=%QT_CAND1%"
  goto :qt_ready
)
if exist "%QT_CAND2%\bin\Qt6Core.dll" (
  set "MMDM_QT_ROOT=%QT_CAND2%"
  goto :qt_ready
)
echo [FAIL] Qt %QT_VERSION% / win64_%QT_ARCH% not found. Candidates tried, in this order: 1>&2
echo [FAIL]   1) %%MMDM_QT_ROOT%% -- not set here 1>&2
if defined QT_MAIN echo [FAIL]   2) "%QT_CAND0%"  (main checkout: git rev-parse --git-common-dir, then ..) 1>&2
if not defined QT_MAIN echo [FAIL]   2) <main>\.dsh\qt\%QT_VERSION%\%QT_ARCH% -- not resolved: git --git-common-dir gave nothing 1>&2
echo [FAIL]   3) "%QT_CAND1%"  (this tree) 1>&2
echo [FAIL]   4) "%QT_CAND2%"  (legacy depth guess) 1>&2
echo [FAIL]   fetch it with: cmd /c "tools\fetch_qt.bat", then point MMDM_QT_ROOT at that prefix 1>&2
exit /b 3

:qt_explicit
if not exist "%MMDM_QT_ROOT%\bin\Qt6Core.dll" (
  echo [FAIL] MMDM_QT_ROOT is set but "%MMDM_QT_ROOT%" has no bin\Qt6Core.dll 1>&2
  echo [FAIL]   an explicitly given path that is wrong must be loud, never a silent fallback 1>&2
  exit /b 4
)

:qt_ready
set "PATH=%MMDM_QT_ROOT%\bin;%PATH%"
if not defined QT_QPA_PLATFORM set "QT_QPA_PLATFORM=offscreen"
rem The offscreen plugin has no font database of its own: Qt 6.11 ships no fonts, so without a
rem hint every label is drawn as tofu boxes -- measured on this machine: 102 colours / 4 KiB
rem with boxes vs 282 colours / 27 KiB with real glyphs. Point it at the system font directory
rem when the caller has not; only for offscreen -- the windows plugin uses the real font database.
if /i "%QT_QPA_PLATFORM%"=="offscreen" if not defined QT_QPA_FONTDIR if exist "%SystemRoot%\Fonts\" set "QT_QPA_FONTDIR=%SystemRoot%\Fonts"

if not exist "%MMDM_GUI_EXE%" (
  echo [FAIL] mmdm_gui.exe not found: "%MMDM_GUI_EXE%" 1>&2
  echo [FAIL]   build it with: cmd /c "tools\build.bat" -- MMDM_QT_ROOT must point at a verified Qt 1>&2
  echo [FAIL]   or set MMDM_GUI_EXE to the exe you want to screenshot 1>&2
  exit /b 1
)

for %%I in ("%MMDM_SCREENSHOT_OUT%") do set "OUT_DIR=%%~dpI"
if not exist "%OUT_DIR%" mkdir "%OUT_DIR%"
if not exist "%OUT_DIR%" (
  echo [FAIL] cannot create the output directory: "%OUT_DIR%" 1>&2
  exit /b 2
)

echo [INFO] mmdm_gui --screenshot "%MMDM_SCREENSHOT_OUT%" %*   platform=%QT_QPA_PLATFORM%
if defined QT_QPA_FONTDIR echo [INFO] QT_QPA_FONTDIR=%QT_QPA_FONTDIR%
"%MMDM_GUI_EXE%" --screenshot "%MMDM_SCREENSHOT_OUT%" %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo [FAIL] mmdm_gui --screenshot exited with rc=%RC% -- the [FAIL] line above names the kind 1>&2
  exit /b %RC%
)
echo [OK] %MMDM_SCREENSHOT_OUT%
exit /b 0
