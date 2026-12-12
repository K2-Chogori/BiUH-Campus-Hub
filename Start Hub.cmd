@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3 -m venv .venv
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import webview,keyring,pypdfium2,PIL,tzdata" 2>nul
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto failed
)
start "" ".venv\Scripts\pythonw.exe" main.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Check Python, WebView2 and requirements.txt. See README.md.
pause
exit /b 1
