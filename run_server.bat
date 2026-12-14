@echo off
REM Chạy server: nhấp đúp rồi mở http://127.0.0.1:8000 (giao diện) hoặc /docs (API)
cd /d %~dp0backend
set PYTHONPATH=%~dp0core;%~dp0backend
if "%KITAKEI_DATA_ROOT%"=="" set KITAKEI_DATA_ROOT=%~dp0data
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
