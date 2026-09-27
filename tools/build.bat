@echo off
rem One-command build: VS 18 vcvars64 + the cmake/ninja shipped inside VS (neither is on PATH).
rem %~dp0 locates the repo root, so this works from any worktree. ASCII only + CRLF: cmd.exe needs it.
setlocal

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "BUILD_DIR=%ROOT%\build"
set "VCVARS=C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat"
set "CMAKE=C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe"
set "NINJA=C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe"

rem Embedded CPython prefix (plan section 4: the PATH python is a broken mise shim).
if not defined MMDM_PYTHON_ROOT set "MMDM_PYTHON_ROOT=C:\Users\korac\AppData\Local\Programs\Python\Python314"

if not exist "%VCVARS%" goto :no_vcvars
if not exist "%CMAKE%" goto :no_cmake
if not exist "%NINJA%" goto :no_cmake

call "%VCVARS%" >nul
rem vcvars64.bat may leave a non-zero errorlevel behind; check the compiler instead.
where cl.exe >nul 2>nul
if errorlevel 1 goto :no_vcvars

echo [INFO] configure %ROOT% -^> %BUILD_DIR%
"%CMAKE%" -S "%ROOT%" -B "%BUILD_DIR%" -G Ninja -DCMAKE_MAKE_PROGRAM="%NINJA%" -DCMAKE_BUILD_TYPE=Release -DPython3_ROOT_DIR="%MMDM_PYTHON_ROOT%" -DMMDM_PYTHON_ROOT="%MMDM_PYTHON_ROOT%" %*
if errorlevel 1 goto :configure_failed

echo [INFO] build
"%CMAKE%" --build "%BUILD_DIR%"
if errorlevel 1 goto :build_failed

if not exist "%BUILD_DIR%\mmdm.exe" goto :no_exe
echo [OK] %BUILD_DIR%\mmdm.exe
exit /b 0

:no_vcvars
echo [FAIL] vcvars64.bat did not put cl.exe on PATH: "%VCVARS%" 1>&2
exit /b 1
:no_cmake
echo [FAIL] the cmake/ninja shipped with VS were not found 1>&2
exit /b 1
:configure_failed
echo [FAIL] cmake configure failed 1>&2
exit /b 2
:build_failed
echo [FAIL] build failed 1>&2
exit /b 3
:no_exe
echo [FAIL] build finished but %BUILD_DIR%\mmdm.exe is missing 1>&2
exit /b 4
