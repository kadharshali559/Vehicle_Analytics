# Real-Time Vehicle Analytics Pipeline

End-to-end computer vision pipeline that ingests live RTSP video via **MediaMTX**, runs real-time vehicle detection, multi-object tracking, secondary vehicle color classification, and line-crossing counting, persists events asynchronously to **PostgreSQL**, and visualizes live metrics, historical tables, and the live annotated stream on a **React.js** dashboard.

---

## System Architecture

```text
  MP4 / Live Camera
         │ (FFmpeg RTSP Push)
         ▼
    ┌──────────┐
    │ MediaMTX │  RTSP (:8554) │ HLS (:8888) │ WebRTC (:8889)
    └────┬─────┘
         │ rtsp://127.0.0.1:8554/traffic
         ▼
  ┌──────────────────────────────────────────────────────────┐
  │ Vision Inference Pipeline                                │
  │  Option A (Target): NVIDIA DeepStream SDK (deepstream/)  │
  │   nvstreammux -> PGIE (nvinfer) -> nvtracker (NvDCF)     │
  │   -> SGIE (nvinfer color) -> nvdsanalytics -> Pad Probe  │
  │  Option B (Windows/CPU Fallback): Python (backend/)      │
  │   YOLOv8n -> ByteTrack -> HSV Color Crop -> Line Counter │
  └──────┬─────────────────────────────────┬─────────────────┘
         │ Async Queue Insert              │ Annotated RTSP Out
         ▼                                 ▼ (rtsp://.../annotated)
  ┌─────────────┐                    ┌──────────┐
  │ PostgreSQL  │                    │ MediaMTX │
  └──────┬──────┘                    └────┬─────┘
         │ SQL                            │ HLS / WebRTC
         ▼                                ▼
  ┌─────────────┐   REST JSON     ┌────────────────┐
  │ FastAPI API ├────────────────►│ React.js UI    │
  │ (:8000)     │                 │ (:5173)        │
  └─────────────┘                 └────────────────┘
```

---

## Project Structure

```text
VehicleAnalytics/
├── backend/
│   ├── main.py                # FastAPI REST API serving PostgreSQL analytics
│   ├── detect.py              # Local Python/CPU vision pipeline (YOLOv8 + ByteTrack)
│   ├── database.py            # PostgreSQL connection & AsyncEventWriter queue worker
│   ├── vehicle_counter.py     # Virtual line-crossing logic + direction + deduplication
│   ├── color_classifier.py    # Center-crop HSV vehicle color classifier
│   ├── tracker.py             # Track ID history manager
│   └── requirements.txt       # Python dependencies
├── config/
│   └── settings.py            # Central .env-backed configuration
├── database/
│   ├── schema.sql             # PostgreSQL vehicle_events table & indexes
│   └── init_db.py             # Database & schema initialization script
├── deepstream/
│   ├── deepstream_vehicle_analytics.py  # NVIDIA DeepStream pyds GStreamer pipeline
│   ├── Dockerfile                       # DeepStream 7.0 GPU container image
│   └── configs/
│       ├── pgie_trafficcamnet_config.txt
│       ├── sgie_vehicle_color_config.txt
│       ├── tracker_config_nvdcf.yml
│       ├── nvdsanalytics_config.txt
│       ├── labels_pgie.txt
│       └── labels_color.txt
├── frontend/                  # React.js + Vite live dashboard (with HLS/WebRTC player)
├── mediamtx/                  # MediaMTX binary & mediamtx.yml configuration
├── models/                    # Primary & secondary model artifacts
├── scripts/                   # PowerShell launch helpers for Windows
├── videos/                    # Sample traffic video assets
├── docker-compose.yml         # Full containerized stack (DeepStream GPU profile)
├── .env.example               # Environment variable template
└── REMAINING_WORK_REPORT.md   # Audit & remaining environment setup checklist
```

---

## Prerequisites

### 1. NVIDIA DeepStream SDK (Production / Linux GPU Target)
- Ubuntu 22.04 LTS + NVIDIA GPU Driver (535+) + CUDA 12.x + TensorRT 8.6+
- **NVIDIA DeepStream SDK 7.0** (or Docker + NVIDIA Container Toolkit using `nvcr.io/nvidia/deepstream:7.0-triton-multiarch`)
- Python bindings (`pyds`) and GStreamer (`python3-gi`, `python3-gst-1.0`)
- Secondary color classification ONNX model placed at `models/color_classifier/vehicle_color_classifier.onnx`

### 2. PostgreSQL (v16+ / v18)
- Install PostgreSQL locally or run via Docker (`postgres:16-alpine`).
- Ensure `postgres` user credentials match `.env`.

### 3. Node.js (v20+ / v22+)
- Required for building and running the React.js dashboard (`frontend/`).

### 4. Python (3.10–3.12), FFmpeg & MediaMTX
- Python virtual environment (`venv/`) with packages from `backend/requirements.txt`.
- MediaMTX (`mediamtx/mediamtx.exe` on Windows or `bluenviron/mediamtx` Docker image).
- FFmpeg (`ffmpeg/bin/ffmpeg.exe` on Windows or system `ffmpeg`).

---

## Configuration

1. Copy `.env.example` to `.env` (already present locally) and verify PostgreSQL credentials:
   ```ini
   DB_HOST=localhost
   DB_PORT=5432
   DB_NAME=vehicle_analytics
   DB_USER=postgres
   DB_PASSWORD=root
   ```
2. Initialize the PostgreSQL database and `vehicle_events` table:
   ```powershell
   .\venv\Scripts\python.exe database\init_db.py
   ```
   Or manually via `psql`:
   ```bash
   psql -U postgres -c "CREATE DATABASE vehicle_analytics;"
   psql -U postgres -d vehicle_analytics -f database/schema.sql
   ```

---

## Execution Commands

### Option A: Windows / Local CPU Execution (YOLOv8 + ByteTrack Fallback)

Open separate PowerShell terminals in `c:\Users\Admin\VehicleAnalytics`:

1. **Start MediaMTX RTSP/HLS/WebRTC Broker:**
   ```powershell
   .\scripts\start_mediamtx.ps1
   ```
2. **Stream Loop Video to RTSP Endpoint (`rtsp://127.0.0.1:8554/traffic`):**
   ```powershell
   .\scripts\stream_traffic.ps1
   ```
   *(Verify playback in VLC via `rtsp://127.0.0.1:8554/traffic`.)*
3. **Start FastAPI Backend (`http://localhost:8000`):**
   ```powershell
   .\scripts\start_api.ps1
   ```
4. **Start Vision Inference Pipeline:**
   ```powershell
   .\scripts\start_pipeline.ps1
   ```
   *(Pass `--headless` to disable the OpenCV window or `--no-rtsp-out` to skip annotated RTSP publishing.)*
5. **Start React Dashboard (`http://localhost:5173`):**
   ```powershell
   .\scripts\start_frontend.ps1
   ```

### Option B: NVIDIA DeepStream Execution (Linux + NVIDIA GPU / Docker)

1. Place your PGIE model (e.g., TrafficCamNet) and SGIE color classifier (`models/color_classifier/vehicle_color_classifier.onnx`) in the configured paths.
2. Start the full GPU stack with Docker Compose:
   ```bash
   docker compose --profile gpu up --build -d
   ```
3. Push the traffic video to MediaMTX:
   ```bash
   ffmpeg -re -stream_loop -1 -i videos/traffic_fixed.mp4 -c:v copy -an -f rtsp -rtsp_transport tcp rtsp://127.0.0.1:8554/traffic
   ```
4. Or run the DeepStream Python app directly inside an NVIDIA DeepStream container/host:
   ```bash
   python3 deepstream/deepstream_vehicle_analytics.py \
     --rtsp-uri rtsp://127.0.0.1:8554/traffic \
     --output-rtsp-uri rtsp://127.0.0.1:8554/annotated
   ```

---

## Pipeline Configuration Details

- **Counting Line & Direction (`COUNTING_LINE_Y=400`):** Vehicles crossing from `y < 400` to `y >= 400` are logged as `inbound`; `y > 400` to `y <= 400` are logged as `outbound`. Each `vehicle_id` is deduplicated in memory so it is only counted once per crossing.
- **DeepStream Configs (`deepstream/configs/`):**
  - `pgie_trafficcamnet_config.txt`: Primary `nvinfer` detector (`gie-unique-id=1`, `process-mode=1`).
  - `tracker_config_nvdcf.yml`: NvDCF multi-object tracker (`nvtracker`) maintaining persistent IDs across frames.
  - `sgie_vehicle_color_config.txt`: Secondary `nvinfer` classifier (`process-mode=2`, `operate-on-gie-id=1`) operating strictly on cropped vehicle bounding boxes.
  - `nvdsanalytics_config.txt`: `nvdsanalytics` line-crossing definitions (`line-crossing-inbound` / `line-crossing-outbound`) on `1280x720` frames.
- **API Endpoints (`backend/main.py`):**
  - `GET /api/health` — API and PostgreSQL connection status
  - `GET /api/counts` — Total, inbound, outbound, last-hour, and today counts
  - `GET /api/vehicles` — Paginated/filtered recent `vehicle_events`
  - `GET /api/colors` — Vehicle count breakdown by color
  - `GET /api/types` — Vehicle count breakdown by class
  - `GET /api/timeline` — Minute-bucketed crossings for the last 60 minutes
  - `GET /api/stream-config` — MediaMTX HLS & WebRTC stream URLs
