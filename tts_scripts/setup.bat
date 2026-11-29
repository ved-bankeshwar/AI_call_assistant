@echo off
setlocal
cd /d "%~dp0"

rem C: is nearly full. Keep pip, temp files, and model weights on this drive.
set "PIP_CACHE_DIR=%~dp0.cache\pip"
set "TEMP=%~dp0.cache\tmp"
set "TMP=%~dp0.cache\tmp"
set "HF_HOME=%~dp0.cache\huggingface"
set "TORCH_HOME=%~dp0.cache\torch"
mkdir "%TEMP%" 2>nul
mkdir "%PIP_CACHE_DIR%" 2>nul

where python >nul 2>&1
if errorlevel 1 (
    echo Python was not found on PATH.
    exit /b 1
)

for /f "delims=" %%i in ('python -c "import sys; print(sys.executable)"') do set "BASE_PY=%%i"
"%BASE_PY%" -c "import sys; raise SystemExit(0 if sys.version_info < (3, 13) else 1)"
if errorlevel 1 (
    echo Kokoro needs Python 3.10, 3.11, or 3.12. This interpreter is 3.13 or newer:
    "%BASE_PY%" -c "import sys; print(sys.version)"
    exit /b 1
)

echo Creating .venvs\tts with %BASE_PY%
"%BASE_PY%" -m venv "%~dp0.venvs\tts"
if errorlevel 1 exit /b 1
set "PY=%~dp0.venvs\tts\Scripts\python.exe"

"%PY%" -m pip install -U pip
if errorlevel 1 exit /b 1
echo Installing CPU PyTorch, Kokoro, and Piper...
"%PY%" -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
if errorlevel 1 exit /b 1
"%PY%" -m pip install soundfile numpy "kokoro>=0.9.4" piper-tts espeakng-loader
if errorlevel 1 exit /b 1
echo Installing Qwen3-TTS and F5-TTS...
"%PY%" -m pip install qwen-tts f5-tts
if errorlevel 1 exit /b 1
echo Pinning the CPU build of PyTorch again so a CUDA wheel was not pulled in...
"%PY%" -m pip install --force-reinstall torch torchaudio --index-url https://download.pytorch.org/whl/cpu
if errorlevel 1 exit /b 1

echo Creating .venvs\chatterbox
"%BASE_PY%" -m venv "%~dp0.venvs\chatterbox"
if errorlevel 1 exit /b 1
set "PYC=%~dp0.venvs\chatterbox\Scripts\python.exe"
"%PYC%" -m pip install -U pip
if errorlevel 1 exit /b 1
"%PYC%" -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
if errorlevel 1 exit /b 1
"%PYC%" -m pip install soundfile numpy chatterbox-tts
if errorlevel 1 exit /b 1
"%PYC%" -m pip install --force-reinstall torch torchaudio --index-url https://download.pytorch.org/whl/cpu
if errorlevel 1 exit /b 1

echo.
echo Setup finished.
echo Generate the comparison clips with:  run_all.bat
endlocal
