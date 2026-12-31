@echo off
rem Makes CrimsonPoE2Companion.exe, which runs without Python.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv || python -m venv .venv || goto failed
)
.venv\Scripts\python -m pip install --disable-pip-version-check -q -r requirements.txt pyinstaller || goto failed
echo Building. This takes a few minutes.
.venv\Scripts\python tools\build.py || goto failed
start "" dist\CrimsonPoE2Companion\CrimsonPoE2Companion.exe
explorer dist\CrimsonPoE2Companion
echo.
echo It's running now. Start it from CrimsonPoE2Companion.exe from here on.
pause
exit /b 0
:failed
echo.
echo The build didn't finish. The message above says why.
pause
exit /b 1
