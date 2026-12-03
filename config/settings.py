"""Project configuration settings loaded from environment variables."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    """Central configuration object for backend, vision pipeline, and DB."""

    # Database
    DB_HOST: str = os.getenv("DB_HOST", "localhost")
    DB_PORT: int = int(os.getenv("DB_PORT", "5432"))
    DB_NAME: str = os.getenv("DB_NAME", "vehicle_analytics")
    DB_USER: str = os.getenv("DB_USER", "postgres")
    DB_PASSWORD: str = os.getenv("DB_PASSWORD", "root")

    # Streams
    RTSP_URL: str = os.getenv("RTSP_URL", "rtsp://127.0.0.1:8554/traffic")
    ANNOTATED_RTSP_URL: str = os.getenv(
        "ANNOTATED_RTSP_URL", "rtsp://127.0.0.1:8554/annotated"
    )
    HLS_BASE_URL: str = os.getenv("HLS_BASE_URL", "http://localhost:8888")
    WEBRTC_BASE_URL: str = os.getenv("WEBRTC_BASE_URL", "http://localhost:8889")

    # Pipeline
    MODEL_PATH: str = os.getenv("MODEL_PATH", str(BASE_DIR / "models" / "yolov8n.pt"))
    COUNTING_LINE_Y: int = int(os.getenv("COUNTING_LINE_Y", "400"))
    CONFIDENCE_THRESHOLD: float = float(os.getenv("CONFIDENCE_THRESHOLD", "0.25"))
    PUSH_ANNOTATED_RTSP: bool = (
        os.getenv("PUSH_ANNOTATED_RTSP", "true").lower() == "true"
    )
    HEADLESS: bool = os.getenv("HEADLESS", "false").lower() == "true"

    # API
    API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
    API_PORT: int = int(os.getenv("API_PORT", "8000"))
    CORS_ORIGINS: list[str] = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://localhost:3000"
        ).split(",")
        if origin.strip()
    ]


settings = Settings()
