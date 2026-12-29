@echo off
rem Opens Aegis Quant on Windows. The Mac version is "Aegis Quant.app".
rem Finds Python and hands over to aegis\launch.py, which does the rest.
setlocal
title Aegis Quant
cd /d "%~dp0"
if not exist "aegis\launch.py" (
  echo.
  echo   Keep this file inside the game's folder and open it from there.
  echo.
  pause
  exit /b 1
)

echo.
echo   Opening Aegis Quant...

rem Use the first Python that works, starting with the game's own.
set "PY="
call :try ".venv\Scripts\python.exe"
call :try py -3
call :try python
for /d %%d in ("%LocalAppData%\Programs\Python\Python3*" "%ProgramFiles%\Python3*") do call :try "%%d\python.exe"
if defined PY goto open

echo.
echo   Aegis Quant needs Python, any version from 3.11 to 3.15. It's free.
echo.
echo   1. Press any key here. The download page opens.
echo   2. Download Python, open the file and choose Install.
echo   3. Open Aegis Quant again.
echo.
pause >nul
start "" "https://www.python.org/downloads/"
exit /b 1

:open
%PY% -m aegis.launch
exit /b

:try
if defined PY exit /b
%* -c "import sys; sys.exit(sys.version_info[:2] not in ((3, 11), (3, 12), (3, 13), (3, 14), (3, 15)))" >nul 2>nul
if not errorlevel 1 set PY=%*
exit /b
