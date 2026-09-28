@echo off
rem saba-harness build: VS vcvars64 + the cmake/ninja shipped inside VS (neither is on PATH).
rem Output: build\saba_dump.exe  ->  copied next to this script (that is the path
rem         tests/test_04_eval.py looks for: .dsh/vendor/saba-harness/saba_dump.exe).
rem Exit-code discipline (same trap as tools/build.bat): capture %ERRORLEVEL% at once,
rem never use a bare `if errorlevel 1` (it means ">= 1", and cmd reports -1 for some link errors).
rem Env overrides for non-standard installs: MMDM_VCVARS / MMDM_CMAKE / MMDM_NINJA.
setlocal

for %%I in ("%~dp0.") do set "HARNESS=%%~fI"
set "BUILD_DIR=%HARNESS%\build"

if not defined MMDM_VCVARS set "MMDM_VCVARS=C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat"
if not defined MMDM_CMAKE set "MMDM_CMAKE=C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe"
if not defined MMDM_NINJA set "MMDM_NINJA=C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe"
set "VCVARS=%MMDM_VCVARS%"
set "CMAKE=%MMDM_CMAKE%"
set "NINJA=%MMDM_NINJA%"

if not exist "%VCVARS%" goto :no_vcvars
if not exist "%CMAKE%" goto :no_cmake
if not exist "%NINJA%" goto :no_cmake

call "%VCVARS%" >nul
rem vcvars64.bat may leave a non-zero errorlevel behind; check the compiler instead.
where cl.exe >nul 2>nul
set "CL_RC=%ERRORLEVEL%"
if not "%CL_RC%"=="0" goto :no_vcvars

echo [INFO] configure %HARNESS% -^> %BUILD_DIR%
call "%CMAKE%" -S "%HARNESS%" -B "%BUILD_DIR%" -G Ninja -DCMAKE_MAKE_PROGRAM="%NINJA%" -DCMAKE_BUILD_TYPE=Release %*
set "CONFIGURE_RC=%ERRORLEVEL%"
if not "%CONFIGURE_RC%"=="0" goto :configure_failed

echo [INFO] build saba_dump + saba_mmdphysics_bullet_compile_check
call "%CMAKE%" --build "%BUILD_DIR%"
set "BUILD_RC=%ERRORLEVEL%"
if not "%BUILD_RC%"=="0" goto :build_failed

if not exist "%BUILD_DIR%\saba_dump.exe" goto :no_exe
copy /y "%BUILD_DIR%\saba_dump.exe" "%HARNESS%\saba_dump.exe" >nul
set "COPY_RC=%ERRORLEVEL%"
if not "%COPY_RC%"=="0" goto :copy_failed
if not exist "%HARNESS%\saba_dump.exe" goto :copy_failed
echo [OK] %HARNESS%\saba_dump.exe
exit /b 0

:no_vcvars
echo [FAIL] vcvars64.bat did not put cl.exe on PATH (rc=%CL_RC%): "%VCVARS%" 1>&2
exit /b 1
:no_cmake
echo [FAIL] the cmake/ninja shipped with VS were not found: "%CMAKE%" / "%NINJA%" 1>&2
exit /b 1
:configure_failed
echo [FAIL] cmake configure failed (rc=%CONFIGURE_RC%); no build was attempted 1>&2
exit /b 2
:build_failed
echo [FAIL] build failed (cmake --build rc=%BUILD_RC%); saba_dump.exe was NOT rebuilt 1>&2
exit /b 3
:no_exe
echo [FAIL] build finished but %BUILD_DIR%\saba_dump.exe is missing 1>&2
exit /b 4
:copy_failed
echo [FAIL] could not copy %BUILD_DIR%\saba_dump.exe to %HARNESS%\saba_dump.exe (rc=%COPY_RC%) 1>&2
exit /b 5
