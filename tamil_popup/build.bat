@echo off
REM Build dist\TamilPopup.exe (single file, no console window).
setlocal
cd /d "%~dp0"

REM --- find a Python that really runs (the Microsoft Store "python" alias does not)
set "PY="
py -3 -c "import sys" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys" >nul 2>nul && set "PY=python"
if not defined PY for %%V in (313 312 311) do (
  if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" set "PY="%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe""
)
if not defined PY (
  echo Python 3.11+ was not found. Install it from https://www.python.org/downloads/
  exit /b 1
)

echo === Installing requirements
%PY% -m pip install -q -r requirements.txt || exit /b 1

echo === Running tests
%PY% -m pytest -q || exit /b 1

if not exist assets\icon.ico %PY% tools\make_icon.py

echo === Building
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name TamilPopup ^
  --icon assets\icon.ico ^
  --add-data "data;data" ^
  --add-data "assets\icon.ico;assets" ^
  --exclude-module tkinter ^
  --exclude-module PyQt6.QtWebEngineCore ^
  --exclude-module PyQt6.QtQml ^
  --exclude-module PyQt6.QtQuick ^
  --exclude-module PyQt6.QtMultimedia ^
  --exclude-module PyQt6.QtPdf ^
  main.py || exit /b 1

echo.
echo === Done: %CD%\dist\TamilPopup.exe
endlocal
