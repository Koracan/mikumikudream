@echo off
rem TICKET 26: 重建 saba oracle harness（5 条 saba 交叉验证用例的独立 oracle）。
rem
rem 2026-09 的一次清理删掉了 .dsh/vendor/saba-harness，而那套 harness 的**源码与构建配方从来没进 git**，
rem 于是 5 条 saba 用例从此**静默跳过**。现在配方住在 tools/saba_harness/（进 git），本脚本按 pin 取回
rem 上游 saba、部署配方、重新构建，并逐项校验（pin / 产物 / 「部署 == 配方」）。
rem
rem pin（唯一一份）在 tools/verify_saba_harness.py：SABA_URL / SABA_REV。
rem 部署位置沿用 vendor 根解析（唯一实现 tools/vendor_refs.py）：
rem   $MMDM_VENDOR_DIR  >  <anchor>\.dsh\vendor  >  祖先们的 <p>\.dsh\vendor
rem
rem 与 build.bat / test.bat / fetch_vendor_refs.bat 同一套嵌入 CPython 纪律（pin = tools\verify_python_pin.py）。
setlocal

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
if not defined MMDM_PYTHON_ROOT set "MMDM_PYTHON_ROOT=C:\Users\korac\AppData\Local\Programs\Python\Python314"
set "PY=%MMDM_PYTHON_ROOT%\python.exe"
set "PYTHON_PIN_CHECK=%ROOT%\tools\verify_python_pin.py"
set "FETCH=%ROOT%\tools\verify_saba_harness.py"

if not exist "%PY%" goto :no_python
if not exist "%PYTHON_PIN_CHECK%" goto :no_python_check
if not exist "%FETCH%" goto :no_fetch_script

echo [INFO] embedded CPython pin check: %PY%
"%PY%" "%PYTHON_PIN_CHECK%" --root "%MMDM_PYTHON_ROOT%"
set "PIN_RC=%ERRORLEVEL%"
if not "%PIN_RC%"=="0" goto :python_pin_failed

echo [INFO] fetch + deploy + build + verify: saba harness
"%PY%" "%FETCH%" --fetch
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :fetch_failed

echo [OK] saba oracle harness 已就位并通过校验
exit /b 0

:no_python
echo [FAIL] the pinned CPython was not found: "%PY%" (MMDM_PYTHON_ROOT=%MMDM_PYTHON_ROOT%) 1>&2
exit /b 5
:no_python_check
echo [FAIL] the CPython pin checker is missing: "%PYTHON_PIN_CHECK%" 1>&2
exit /b 5
:no_fetch_script
echo [FAIL] the saba harness fetch script is missing: "%FETCH%" 1>&2
exit /b 5
:python_pin_failed
echo [FAIL] embedded CPython pin check failed (rc=%PIN_RC%): "%MMDM_PYTHON_ROOT%" is not the pinned interpreter 1>&2
exit /b 1
:fetch_failed
echo [FAIL] saba harness fetch/build/verify failed (rc=%RC%); pin was NOT waived 1>&2
exit /b 2
