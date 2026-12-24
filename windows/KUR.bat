@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo WaweFinance for DİA - kurulum
echo.
where python >nul 2>nul || (
  echo Python bulunamadi. https://www.python.org/downloads/ adresinden kurun;
  echo kurarken "Add python.exe to PATH" kutusu isaretli olsun. Sonra bu dosyayi yeniden calistirin.
  pause
  exit /b 1
)
python -m pip install --upgrade pip
python -m pip install -r gereksinimler.txt || (
  echo Paketler kurulamadi. Internet baglantisini kontrol edip yeniden deneyin.
  pause
  exit /b 1
)
rem Mac'ten gelen kayitlar yalnizca ilk kurulumda kopyalanir; kayit klasoru varsa dokunulmaz
if not exist "%APPDATA%\DIA Fatura\kesilenler.json" (
  mkdir "%APPDATA%\DIA Fatura" 2>nul
  xcopy /Y /Q "..\veri\*.json" "%APPDATA%\DIA Fatura\" >nul
  echo Mac'ten gelen kayitlar "%APPDATA%\DIA Fatura" klasorune kopyalandi.
) else (
  echo Kayit klasoru zaten var, dokunulmadi: "%APPDATA%\DIA Fatura"
)
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\WaweFinance for DIA.lnk');$s.TargetPath='%~dp0BASLAT.bat';$s.WorkingDirectory='%~dp0';$s.WindowStyle=7;$s.Save()"
echo.
echo Kurulum bitti. Masaustundeki "WaweFinance for DIA" kisayoluyla acin.
echo Fatura kesmeden once DIA ekran noktalari olculmeli: WINDOWS_TASIMA.md, 8. bolum.
pause
