@echo off
setlocal
set DATABASE_URL=mysql+pymysql://root:Westbrook35kd@127.0.0.1:3306/chat_medical?charset=utf8mb4
cd /d D:\B747-400\chat-medical\my-medical-web\backend
py -3.11 check_mysql.py || exit /b 1
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8000" ^| findstr "LISTENING"') do taskkill /PID %%a /F >nul 2>nul
py -3.11 -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
