@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONDONTWRITEBYTECODE=1"
py -3 -c "import sys, tkinter; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto withpy
python -c "import sys, tkinter; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto withpython
echo Install Python 3.10 or newer for Windows with Tcl/Tk and the Python launcher.
echo https://www.python.org/downloads/windows/
set "rc=1"
goto finish
:withpy
py -3 "project.py" %*
set "rc=%errorlevel%"
goto finish
:withpython
python "project.py" %*
set "rc=%errorlevel%"
:finish
popd
if /i "%~1"=="install" goto waituser
if /i "%~1"=="test" goto waituser
if "%rc%"=="0" exit /b 0
:waituser
echo.
pause
exit /b %rc%
