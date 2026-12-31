@echo off
setlocal enabledelayedexpansion

set "ROOT_DIR=%~dp0"
if not defined CODESYS_IN_DIR set "CODESYS_IN_DIR=%ROOT_DIR%"
if not defined CODESYS_OUT_DIR set "CODESYS_OUT_DIR=%CODESYS_IN_DIR%exported"
if not exist "%CODESYS_OUT_DIR%" mkdir "%CODESYS_OUT_DIR%"
set "LAUNCH_LOG=%CODESYS_OUT_DIR%\launcher.log"

rem Auto-detect latest CODESYS V3.5 installation unless CODESYS_DIR is preset
set "CDS_VER_DIR="
if not defined CODESYS_DIR (
    for /d %%D in ("C:\Program Files\CODESYS 3.5.*") do (
        if exist "%%~D\CODESYS\Common\CODESYS.exe" (
            set "CODESYS_DIR=%%~D\CODESYS"
            set "CDS_VER_DIR=%%~nxD"
        )
    )
)
if not defined CODESYS_DIR (
    echo ERROR: CODESYS V3.5 installation not found under "C:\Program Files\CODESYS 3.5.*".
    echo Set CODESYS_DIR to your CODESYS folder and re-run.
    exit /b 1
)

set "CDS_EXE=%CODESYS_DIR%\Common\CODESYS.exe"
set "CDS_PROF=%CODESYS_PROFILE%"

if not defined CDS_PROF (
    for %%D in ("%CODESYS_DIR%\Profiles" "C:\ProgramData\CODESYS\Profiles" "%APPDATA%\CODESYS\Profiles") do (
        if exist "%%~D" (
            for %%P in ("%%~D\*.profile") do set "CDS_PROF=%%~nP"
        )
    )
)

rem Derive default profile name from "CODESYS 3.5.<SP>.<Patch*10>" if no .profile file was found
if not defined CDS_PROF if defined CDS_VER_DIR (
    set "VER_STR=!CDS_VER_DIR:CODESYS =!"
    for /f "tokens=1-4 delims=." %%a in ("!VER_STR!") do (
        set "V_MAJ=%%a"
        set "V_MIN=%%b"
        set "V_SP=%%c"
        set "V_PAT=%%d"
    )
    if defined V_SP (
        if not defined V_PAT set "V_PAT=0"
        if "!V_PAT!"=="0" (
            set "CDS_PROF=CODESYS V!V_MAJ!.!V_MIN! SP!V_SP!"
        ) else if "!V_PAT!"=="00" (
            set "CDS_PROF=CODESYS V!V_MAJ!.!V_MIN! SP!V_SP!"
        ) else (
            set /a "P_NUM=!V_PAT! / 10"
            set /a "P_REM=!V_PAT! %% 10"
            if !P_REM! EQU 0 (
                set "CDS_PROF=CODESYS V!V_MAJ!.!V_MIN! SP!V_SP! Patch !P_NUM!"
            ) else (
                set "CDS_PROF=CODESYS V!V_MAJ!.!V_MIN! SP!V_SP! Patch !V_PAT!"
            )
        )
    )
)

if not defined CDS_PROF (
    echo ERROR: Could not detect CODESYS profile name. Set CODESYS_PROFILE and re-run.
    exit /b 1
)

echo ============================================================ > "%LAUNCH_LOG%"
echo [%DATE% %TIME%] Launcher start >> "%LAUNCH_LOG%"
echo Input dir : %CODESYS_IN_DIR% >> "%LAUNCH_LOG%"
echo Output dir: %CODESYS_OUT_DIR% >> "%LAUNCH_LOG%"
echo CODESYS   : %CDS_EXE% >> "%LAUNCH_LOG%"
echo Profile   : !CDS_PROF! >> "%LAUNCH_LOG%"

echo Using CODESYS: "%CDS_EXE%"
echo Using Profile: "!CDS_PROF!"
echo Script:        "%ROOT_DIR%export_codesys_batch.py"
echo Output dir:    "%CODESYS_OUT_DIR%"
echo.

"%CDS_EXE%" --profile="!CDS_PROF!" --noUI --runscript="%ROOT_DIR%export_codesys_batch.py" >> "%LAUNCH_LOG%" 2>&1
set "RC=%ERRORLEVEL%"

echo [%DATE% %TIME%] CODESYS exited with code %RC% >> "%LAUNCH_LOG%"
echo CODESYS exited with code %RC%
if exist "%CODESYS_OUT_DIR%\batch_report.txt" (
    echo --- batch_report.txt ---
    type "%CODESYS_OUT_DIR%\batch_report.txt"
) else (
    echo NOTE: batch_report.txt was not created. Check "%LAUNCH_LOG%".
)
exit /b %RC%
