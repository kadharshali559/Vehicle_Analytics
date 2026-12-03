$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
Set-Location $Root

Write-Host "1. Checking PostgreSQL database..."
& ".\venv\Scripts\python.exe" database\init_db.py
if ($LASTEXITCODE -ne 0) {
    Write-Host "Database setup failed. Check DB_PASSWORD in .env and make sure PostgreSQL is running." -ForegroundColor Red
    exit 1
}

Write-Host "2. Starting MediaMTX..."
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root'; .\mediamtx\mediamtx.exe .\mediamtx\mediamtx.yml"
Start-Sleep -Seconds 2

Write-Host "3. Starting FFmpeg RTSP video stream..."
$Ffmpeg = Join-Path $Root "ffmpeg\bin\ffmpeg.exe"
$Video = Join-Path $Root "videos\traffic_fixed.mp4"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "& '$Ffmpeg' -re -stream_loop -1 -i '$Video' -c:v copy -an -f rtsp -rtsp_transport tcp rtsp://127.0.0.1:8554/traffic"
Start-Sleep -Seconds 2

Write-Host "4. Starting FastAPI backend (http://localhost:8000)..."
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root'; .\venv\Scripts\python.exe -m uvicorn backend.app:app --port 8000"

Write-Host "5. Starting React dashboard (http://localhost:5173)..."
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root\frontend'; npm run dev"
Start-Sleep -Seconds 2

Write-Host "6. Starting vehicle detection pipeline (press 'q' in video window or Ctrl+C to stop)..."
& ".\venv\Scripts\python.exe" backend\detect.py
