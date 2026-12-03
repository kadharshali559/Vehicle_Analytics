# Vehicle Analytics Pipeline

A real-time vehicle detection, color classification, and line-crossing analytics app. It streams traffic video over RTSP via MediaMTX, detects and tracks vehicles with YOLOv8 + ByteTrack, logs line crossings to PostgreSQL, and displays live stats and video on a React dashboard.

## Stack

- **Video Stream:** MediaMTX + FFmpeg (RTSP & HLS)
- **Vision Pipeline:** Python, OpenCV, Ultralytics YOLOv8 + ByteTrack, HSV color classification
- **Database:** PostgreSQL (`vehicle_events` table)
- **Backend API:** FastAPI
- **Frontend:** React + Vite + `hls.js`

## Project Files

- `backend/detect.py` - reads the RTSP stream, runs detection/tracking, classifies color, counts line crossings, and pushes annotated video back to MediaMTX
- `backend/color.py` - crops the center of each vehicle box and estimates dominant color in HSV
- `backend/db.py` - PostgreSQL connection helper and background queue thread for non-blocking inserts
- `backend/app.py` - FastAPI endpoints (`/api/health`, `/api/summary`, `/api/events`)
- `database/schema.sql` & `database/init_db.py` - creates the database and `vehicle_events` table
- `frontend/src/App.jsx` - dashboard UI with live counts, color breakdown, HLS stream player, and recent events table
- `run.ps1` - starts MediaMTX, FFmpeg, FastAPI, React, and the detection script

## Setup

1. **Prerequisites:** Python 3.10+, PostgreSQL, Node.js, FFmpeg, and MediaMTX (`mediamtx/mediamtx.exe` and `ffmpeg/bin/ffmpeg.exe` are already in the project folder).
2. **Environment config:** Copy `.env.example` to `.env` (or edit `.env`) and set your PostgreSQL password (`DB_PASSWORD`).
3. **Python environment** (if setting up fresh):
   ```powershell
   python -m venv venv
   .\venv\Scripts\pip install -r backend\requirements.txt
   ```
4. **Frontend packages** (if setting up fresh):
   ```powershell
   cd frontend
   npm install
   ```
5. **Initialize PostgreSQL:**
   ```powershell
   .\venv\Scripts\python.exe database\init_db.py
   ```

## Running the Project

Easiest way (starts everything together):

```powershell
.\run.ps1
```

Then open **http://localhost:5173** in your browser.

If you prefer running each service manually in separate terminals:

```powershell
# Terminal 1 - MediaMTX
.\mediamtx\mediamtx.exe .\mediamtx\mediamtx.yml

# Terminal 2 - Stream sample video to RTSP
.\ffmpeg\bin\ffmpeg.exe -re -stream_loop -1 -i videos\traffic_fixed.mp4 -c:v copy -an -f rtsp -rtsp_transport tcp rtsp://127.0.0.1:8554/traffic

# Terminal 3 - FastAPI server
.\venv\Scripts\python.exe -m uvicorn backend.app:app --port 8000

# Terminal 4 - React dashboard
cd frontend
npm run dev

# Terminal 5 - Vehicle detection pipeline
.\venv\Scripts\python.exe backend\detect.py
```

Useful flags for `backend/detect.py`:
- `--source videos/traffic_fixed.mp4` to test directly on a local file without MediaMTX
- `--headless` to disable the OpenCV window
- `--no-rtsp-out` to skip publishing the annotated RTSP stream
- `--no-db` to run without PostgreSQL
