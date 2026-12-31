@echo off
setlocal
cd /d "%~dp0"
python -m PyInstaller --clean --noconfirm --onefile --windowed --icon solo.ico --name FL-Project-Launcher app.py
exit /b %errorlevel%
