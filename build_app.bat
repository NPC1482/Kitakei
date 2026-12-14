@echo off
REM ============================================================================
REM  Đóng gói Ukitake thành ứng dụng Windows:  dist\Ukitake\Ukitake.exe  +  dist\Ukitake.zip
REM  Cần: Python 3.10+ (python.org, có tick "tcl/tk"). Node chỉ cần nếu muốn build lại giao diện.
REM  Nhấp đúp file này. Lần đầu mất vài phút (tải thư viện).
REM ============================================================================
setlocal
chcp 65001 >nul
cd /d %~dp0

echo [1/5] Tao moi truong build rieng (.venv-build)...
if not exist .venv-build\Scripts\python.exe (
    python -m venv .venv-build || goto :err
)
set PY=.venv-build\Scripts\python.exe

echo [2/5] Cai thu vien...
%PY% -m pip install --upgrade pip >nul
%PY% -m pip install -r requirements.txt pyinstaller || goto :err

echo [3/5] Build giao dien (frontend)...
where npm >nul 2>nul
if %errorlevel%==0 (
    pushd frontend
    call npm ci || (popd & goto :err)
    call npm run build || (popd & goto :err)
    popd
) else (
    echo     Khong co Node - dung ban giao dien da build san trong frontend\dist
    if not exist frontend\dist\index.html goto :err
)

echo [4/5] Chay test truoc khi dong goi...
%PY% run_tests.py || goto :err

echo [5/5] Dong goi bang PyInstaller...
%PY% -m PyInstaller packaging\ukitake.spec --noconfirm --clean || goto :err

echo Tu kiem tra ban dong goi...
start "" /wait dist\Ukitake\Ukitake.exe --self-test --report dist\self-test.txt
set RC=%errorlevel%
type dist\self-test.txt
if not "%RC%"=="0" goto :err

powershell -NoProfile -Command "Compress-Archive -Path 'dist\Ukitake' -DestinationPath 'dist\Ukitake.zip' -Force"

echo.
echo ============================================================
echo  XONG:  dist\Ukitake\Ukitake.exe   (gui cho nguoi khac: dist\Ukitake.zip)
echo ============================================================
pause
exit /b 0

:err
echo.
echo *** LOI - xem thong bao phia tren ***
pause
exit /b 1
