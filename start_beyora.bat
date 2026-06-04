@echo off
echo ===================================================
echo        BEYORA INTELLIGENCE OS - STARTUP SCRIPT
echo ===================================================
echo.

echo [1/5] Starting Redis Server...
start "Redis Server" cmd /c "redis-server.exe"

:: Wait 2 seconds for Redis to initialize
timeout /t 2 /nobreak >nul

echo [2/5] Starting Backend API (Port 8000)...
start "BEYORA Backend API" cmd /k ".venv\Scripts\uvicorn api.main:app --host 127.0.0.1 --port 8000 --env-file .env"

echo [3/5] Starting Intelligence Engine (Phase 11.5)...
start "BEYORA Intelligence Engine" cmd /k ".venv\Scripts\python run_phase2.py"

echo [4/5] Starting Frontend Dashboard (Port 3002)...
cd frontend
start "BEYORA Frontend UI" cmd /k "npm run dev -- -p 3002"
cd ..

echo [5/5] Starting Cloudflare Global Tunnel...
start "BEYORA Cloudflare Tunnel" cmd /k ".\cloudflared.exe tunnel --url http://localhost:3002"

echo.
echo ===================================================
echo ALL SYSTEMS ONLINE. 
echo You can now safely close your code editor!
echo The background windows will keep BEYORA running.
echo ===================================================
