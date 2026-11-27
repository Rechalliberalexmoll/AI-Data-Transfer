@echo off
setlocal

cd /d "%~dp0"

echo [1/4] Checking Python 3.12...
py -3.12 --version
if errorlevel 1 (
    echo Python 3.12 not found.
    pause
    exit /b 1
)

echo [2/4] Creating virtual environment if needed...
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv
    if errorlevel 1 (
        echo Failed to create virtual environment.
        pause
        exit /b 1
    )
)

echo [3/4] Installing build dependency...
call ".venv\Scripts\activate.bat"
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt
if errorlevel 1 (
    echo Failed to install dependencies.
    pause
    exit /b 1
)

echo [4/4] Building one-file exe...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist ChatGPT-Data-Transfer.spec del /q ChatGPT-Data-Transfer.spec

python -m PyInstaller ^
  --noconfirm ^
  --clean ^
  --onefile ^
  --windowed ^
  --name ChatGPT-Data-Transfer ^
  --icon "assets\icon.ico" ^
  --add-data "assets;assets" ^
  app.py

if errorlevel 1 (
    echo Build failed.
    pause
    exit /b 1
)

echo.
echo ============================================
echo  Build complete!
echo  Output: dist\ChatGPT-Data-Transfer.exe
echo ============================================
pause
