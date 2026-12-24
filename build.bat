@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set "ZIP=GTATravelExplorer_Windows11.zip"
set "STAGE=cleanup"
if exist "%ZIP%" del /f /q "%ZIP%"
if exist "%ZIP%" goto err
if exist selftest.log del /f /q selftest.log
set "STAGE=venv"
if not exist .venv\Scripts\python.exe (py -3.14 -m venv .venv || python -m venv .venv)
set "PY=.venv\Scripts\python.exe"
%PY% -c "import sys,struct;sys.exit(not(sys.version_info[:2]==(3,14) and struct.calcsize('P')==8))" || goto err
set "STAGE=dependencies"
%PY% -m pip install --upgrade pip || goto err
%PY% -m pip install -r requirements.txt || goto err
set "STAGE=photos"
%PY% fetch_photos.py || goto err
set "STAGE=unit-tests"
%PY% -m unittest discover -s tests -v || goto err
set "STAGE=source-selftest"
%PY% main.py --selftest || goto err
set "STAGE=pyinstaller"
%PY% -m PyInstaller --noconfirm --clean --windowed --name GTATravelExplorer --add-data "assets;assets" --collect-all rapidocr --collect-all onnxruntime main.py || goto err
set "STAGE=exe-selftest"
if exist selftest.log del /f /q selftest.log
start "" /wait dist\GTATravelExplorer\GTATravelExplorer.exe --selftest
if %errorlevel% neq 0 goto err
if not exist selftest.log goto err
type selftest.log
set "STAGE=readme"
copy /y README.md dist\GTATravelExplorer\ >nul || goto err
set "STAGE=zip"
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; Compress-Archive -Force -Path dist\GTATravelExplorer -DestinationPath '%ZIP%'" || goto err
set "STAGE=verify-zip"
%PY% verify_zip.py "%ZIP%" || goto err
echo READY: %ZIP%
if not defined CI pause
exit /b 0
:err
>>selftest.log echo BUILD FAILED at stage: %STAGE%
if exist "%ZIP%" del /f /q "%ZIP%"
echo BUILD FAILED at stage: %STAGE%. See messages above and selftest.log
if not defined CI pause
exit /b 1
