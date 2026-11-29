@echo off
setlocal
cd /d "%~dp0\.."
set "HF_HOME=%~dp0.cache\huggingface"
set "HUGGINGFACE_HUB_CACHE=%~dp0.cache\huggingface\hub"
set "HF_HUB_DISABLE_XET=1"
set "TEMP=%~dp0.cache\tmp"
set "TMP=%TEMP%"
mkdir "%TEMP%" 2>nul
"%~dp0..\tts_scripts\.venvs\tts\Scripts\python.exe" "%~dp0run_qwen.py" %*
endlocal
