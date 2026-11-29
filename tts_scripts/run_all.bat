@echo off
setlocal
cd /d "%~dp0"
set "HF_HOME=%~dp0.cache\huggingface"
set "HUGGINGFACE_HUB_CACHE=%~dp0.cache\huggingface\hub"
set "TORCH_HOME=%~dp0.cache\torch"
set "TEMP=%~dp0.cache\tmp"
set "TMP=%~dp0.cache\tmp"
mkdir "%TEMP%" 2>nul

if not exist "%~dp0.venvs\tts\Scripts\python.exe" (
    echo Run setup.bat first. The virtual environments are not created yet.
    exit /b 1
)

"%~dp0.venvs\tts\Scripts\python.exe" "%~dp0run_all.py" %*
endlocal
