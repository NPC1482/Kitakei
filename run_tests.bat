@echo off
REM Chạy toàn bộ test (core + backend). Thêm -v để xem từng test.
cd /d %~dp0
python run_tests.py %*
pause
