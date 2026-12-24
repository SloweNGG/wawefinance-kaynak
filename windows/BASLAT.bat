@echo off
cd /d "%~dp0"
rem Python 3.15 ile program bir kez kendiliginden kapandi (04.11.2026); varsa 3.14 kullanilir
set "PY314=%LOCALAPPDATA%\Python\pythoncore-3.14-64\pythonw.exe"
if exist "%PY314%" (start "" "%PY314%" uygulama.pyw & goto :eof)
where pythonw >nul 2>nul && (start "" pythonw uygulama.pyw) || (start "" pyw -3 uygulama.pyw)
