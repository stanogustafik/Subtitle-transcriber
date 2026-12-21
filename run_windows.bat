@echo off
rem Spustí aplikáciu zo zdrojov (bez .exe, ak ho Windows blokuje). Potrebuje Python 3.10+ (python.org).
cd /d "%~dp0"
if not exist .venv ( python -m venv .venv || goto :err )
call .venv\Scripts\activate.bat
python -m pip install -q -r requirements.txt || goto :err
python desktop.py
exit /b 0
:err
echo Spustenie zlyhalo. Je nainstalovany Python 3.10 alebo novsi?
pause
exit /b 1
