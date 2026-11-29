@echo off
REM HandMouse launcher. First run: creates a virtual environment, installs
REM requirements and downloads the face model. Later runs start in ~2 s.
REM   run.bat            start in the background (tray icon)
REM   run.bat --console  start with a console window showing the log
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [HandMouse] First run: setting up. This takes a few minutes.
    set "PY="
    for %%V in (3.12 3.11 3.13 3.10) do (
        if not defined PY ( py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V" )
    )
    if not defined PY ( python -c "import sys; assert (3,10)<=sys.version_info[:2]<=(3,13)" >nul 2>&1 && set "PY=python" )
    if not defined PY (
        echo [HandMouse] Python 3.10-3.13 is required, 3.12 recommended. Get it from https://www.python.org/downloads/
        echo             and tick "Add python.exe to PATH" during install.
        pause
        exit /b 1
    )
    call %%PY%% -m venv .venv || ( echo venv creation failed & pause & exit /b 1 )
    ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || ( echo pip install failed & pause & exit /b 1 )
)

if not exist "models\hand_landmarker.task" (
    ".venv\Scripts\python.exe" setup_model.py || ( pause & exit /b 1 )
)

if /i "%~1"=="--console" (
    ".venv\Scripts\python.exe" -m handmouse --console %2 %3 %4
) else (
    start "" ".venv\Scripts\pythonw.exe" -m handmouse %*
    echo [HandMouse] Running in the background. Look for the blue hand in the tray. Ctrl+Alt+H turns it on/off.
)
endlocal
