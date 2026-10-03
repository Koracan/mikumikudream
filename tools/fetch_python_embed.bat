@echo off
rem Fetch the PINNED official Windows embeddable CPython package and verify it against the sha256
rem published on python.org's release page (ticket 02).
rem
rem TWO SEPARATE THINGS (do not mix them up):
rem   * the COMPATIBILITY PIN is a SERIES (major.minor). The one source is tools\verify_python_pin.py
rem     (PIN_SERIES), checked below before anything runs -- any patch of that series is accepted.
rem   * WHICH ARCHIVE WE SHIP is a FACT, not a pin: tools\python_embed.py holds it as
rem     SHIPPED_VERSION + PUBLISHED_SHA256 (the archive's identity is its hash), together with the
rem     release page it was read from, so anyone can re-read it instead of trusting a number.
rem   * landing place: <repo>\.dsh\embed\python-3.XX.Y-embed-amd64.zip (.dsh is gitignored; the
rem     12 MB official archive must never enter git).
rem
rem EXIT-CODE DISCIPLINE: same rule as build.bat -- 'call' / run a command then capture
rem %ERRORLEVEL% into a variable IMMEDIATELY; never a bare 'if errorlevel 1' (cmd reports -1 for
rem some failures and that is ">= 1").
rem
rem Env overrides:
rem   MMDM_PYTHON_ROOT          - the interpreter of the pinned series (the one on PATH is a different patch version; the pin compares series only, so that does not matter)
rem   MMDM_PYTHON_EMBED_ZIP     - verify THIS archive instead of downloading (offline / air-gapped)
rem   MMDM_EMBED_DIR            - where the archive goes (default <repo>\.dsh\embed)
setlocal

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
if not defined MMDM_PYTHON_ROOT set "MMDM_PYTHON_ROOT=C:\Users\korac\AppData\Local\Programs\Python\Python314"
set "PY=%MMDM_PYTHON_ROOT%\python.exe"
set "PYTHON_PIN_CHECK=%ROOT%\tools\verify_python_pin.py"
set "EMBED_TOOL=%ROOT%\tools\python_embed.py"

if not exist "%PY%" goto :no_python
if not exist "%PYTHON_PIN_CHECK%" goto :no_python_check
if not exist "%EMBED_TOOL%" goto :no_tool

echo [INFO] embedded CPython pin check: %PY%
"%PY%" "%PYTHON_PIN_CHECK%" --root "%MMDM_PYTHON_ROOT%"
set "PIN_RC=%ERRORLEVEL%"
if not "%PIN_RC%"=="0" goto :python_pin_failed

echo [INFO] embeddable package: version and sha256 source
"%PY%" "%EMBED_TOOL%" --print-info
set "INFO_RC=%ERRORLEVEL%"
if not "%INFO_RC%"=="0" goto :info_failed

if defined MMDM_PYTHON_EMBED_ZIP goto :verify_local
echo [INFO] download + verify into .dsh\embed
"%PY%" "%EMBED_TOOL%" --fetch
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :failed
echo [OK] embeddable CPython is pinned and verified
exit /b 0

:verify_local
echo [INFO] verify the archive given by MMDM_PYTHON_EMBED_ZIP: %MMDM_PYTHON_EMBED_ZIP%
"%PY%" "%EMBED_TOOL%" --archive "%MMDM_PYTHON_EMBED_ZIP%"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :failed
if not defined MMDM_EMBED_DIR set "MMDM_EMBED_DIR=%ROOT%\.dsh\embed"
if not exist "%MMDM_EMBED_DIR%" mkdir "%MMDM_EMBED_DIR%"
set "MKD=%ERRORLEVEL%"
if not "%MKD%"=="0" goto :mkdir_failed
copy /y "%MMDM_PYTHON_EMBED_ZIP%" "%MMDM_EMBED_DIR%\" >nul
set "CPRC=%ERRORLEVEL%"
if not "%CPRC%"=="0" goto :copy_failed
echo [OK] verified and placed into %MMDM_EMBED_DIR%
exit /b 0

:no_python
echo [FAIL] python not found: "%PY%" (set MMDM_PYTHON_ROOT to the real interpreter) 1>&2
exit /b 1
:no_python_check
echo [FAIL] the CPython pin checker is missing: "%PYTHON_PIN_CHECK%" 1>&2
exit /b 5
:no_tool
echo [FAIL] the embeddable-package tool is missing: "%EMBED_TOOL%" 1>&2
exit /b 5
:python_pin_failed
echo [FAIL] embedded CPython pin check failed (rc=%PIN_RC%); the [FAIL] line above names found vs expected 1>&2
exit /b 6
:info_failed
echo [FAIL] could not print the embeddable package pin (rc=%INFO_RC%) 1>&2
exit /b 7
:mkdir_failed
echo [FAIL] cannot create "%MMDM_EMBED_DIR%" (rc=%MKD%) 1>&2
exit /b 10
:copy_failed
echo [FAIL] cannot copy the verified archive into "%MMDM_EMBED_DIR%" (rc=%CPRC%) 1>&2
exit /b 11
:failed
echo [FAIL] the embeddable CPython package is NOT pinned/verified (rc=%RC%); nothing usable was placed 1>&2
exit /b 8
