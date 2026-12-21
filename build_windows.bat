@echo off
rem Builds dist\SubtitleTranscriber.exe (run on Windows with Python 3.10+ installed)
cd /d "%~dp0"
python -m pip install -r requirements.txt pyinstaller || goto :err
python build.py || goto :err
echo.
echo Done: dist\SubtitleTranscriber.exe
pause
exit /b 0
:err
echo Build failed.
pause
exit /b 1
