@echo off
cd /d "%~dp0"
"tts_scripts\.venvs\tts\Scripts\python.exe" -u "tts_scripts\kokoro_service.py"
