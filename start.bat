@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv || python -m venv .venv || goto failed
)
.venv\Scripts\python -c "import PySide6, numpy, velopack" 2>nul || .venv\Scripts\python -m pip install -r requirements.txt || goto failed
.venv\Scripts\python tools\build_solver.py --if-needed || (echo The crafting solver couldn't be built, so the Crafting window won't work. The rest does. & pause)
start "" .venv\Scripts\pythonw -m poe2_companion
exit /b 0
:failed
echo.
echo Setup failed. Check that Python 3.11 or newer is installed, then try again.
pause
exit /b 1
