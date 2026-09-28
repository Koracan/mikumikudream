@echo off
rem TICKET 02: re-generate the vendor REFERENCE SOURCES that the three verify_*_vendor.py
rem scripts compare against. They do NOT live in git (.dsh is gitignored) and a 2026-09 cleanup
rem deleted the old copies, which turned all three scripts into permanently-FAILing dead scripts.
rem
rem Where they land: the vendor root resolved by tools/vendor_refs.py --
rem   $MMDM_VENDOR_DIR  >  <anchor>\.dsh\vendor  >  ancestors' <p>\.dsh\vendor
rem (anchor = this repo/worktree root, so <repo>\.dsh\wt\<name> finds <repo>\.dsh\vendor).
rem
rem Every pin is checked WHILE fetching and a mismatch is a HARD failure (non-zero + [FAIL]):
rem   nanoem  -> the pinned commit must be present in the clone
rem   bullet  -> the downloaded tarball sha256 must equal TGZ_SHA256
rem   alembic -> tag 1.8.12, imath -> tag v3.2.1 must resolve to the pinned commits
rem Each pin lives in exactly one place: the matching tools/verify_*_vendor.py.
rem
rem Same embedded-CPython discipline as build.bat / test.bat (pin = tools\verify_python_pin.py).
setlocal

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
if not defined MMDM_PYTHON_ROOT set "MMDM_PYTHON_ROOT=C:\Users\korac\AppData\Local\Programs\Python\Python314"
set "PY=%MMDM_PYTHON_ROOT%\python.exe"
set "PYTHON_PIN_CHECK=%ROOT%\tools\verify_python_pin.py"

if not exist "%PY%" goto :no_python
if not exist "%PYTHON_PIN_CHECK%" goto :no_python_check

echo [INFO] embedded CPython pin check: %PY%
"%PY%" "%PYTHON_PIN_CHECK%" --root "%MMDM_PYTHON_ROOT%"
set "PIN_RC=%ERRORLEVEL%"
if not "%PIN_RC%"=="0" goto :python_pin_failed

echo [INFO] fetch + verify: nanoem
"%PY%" "%ROOT%\tools\verify_nanoem_vendor.py" --fetch
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :nanoem_failed

echo [INFO] fetch + verify: bullet-2.76
"%PY%" "%ROOT%\tools\verify_bullet_vendor.py" --fetch
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :bullet_failed

echo [INFO] fetch + verify: alembic + imath
"%PY%" "%ROOT%\tools\verify_alembic_vendor.py" --fetch
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :alembic_failed

echo [OK] vendor reference sources fetched and verified (all three pins checked while fetching)
exit /b 0

:no_python
echo [FAIL] the pinned CPython was not found: "%PY%" (MMDM_PYTHON_ROOT=%MMDM_PYTHON_ROOT%) 1>&2
exit /b 5
:no_python_check
echo [FAIL] the CPython pin checker is missing: "%PYTHON_PIN_CHECK%" 1>&2
exit /b 5
:python_pin_failed
echo [FAIL] embedded CPython pin check failed (rc=%PIN_RC%): "%MMDM_PYTHON_ROOT%" is not the pinned interpreter 1>&2
exit /b 1
:nanoem_failed
echo [FAIL] nanoem reference source fetch/verify failed (rc=%RC%); pin was NOT waived 1>&2
exit /b 2
:bullet_failed
echo [FAIL] bullet-2.76 reference source fetch/verify failed (rc=%RC%); pin was NOT waived 1>&2
exit /b 3
:alembic_failed
echo [FAIL] alembic/imath reference source fetch/verify failed (rc=%RC%); pin was NOT waived 1>&2
exit /b 4
