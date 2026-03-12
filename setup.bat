@echo off
echo ============================================
echo   Universal Transcript Tool - Setup
echo ============================================
echo.

:: Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not in PATH.
    echo Please install Python 3.10 or later from https://www.python.org/downloads/
    echo Make sure to check "Add Python to PATH" during installation.
    echo.
    pause
    exit /b 1
)

echo Python found:
python --version
echo.

:: Install dependencies
echo Installing required packages...
echo.
pip install -r "%~dp0requirements.txt"
if errorlevel 1 (
    echo.
    echo ERROR: Failed to install some packages. Please check the output above.
    pause
    exit /b 1
)

echo.
echo ============================================
echo   Setup complete!
echo ============================================
echo.
echo To run the tool, double-click "TranscriptTool.bat"
echo Transcripts will be saved to your Desktop\Transcripts folder.
echo.
pause
