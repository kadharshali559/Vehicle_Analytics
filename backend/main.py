"""FastAPI backend serving real-time and historical vehicle analytics from PostgreSQL."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.database import get_connection  # noqa: E402
from config.settings import settings  # noqa: E402

logger = logging.getLogger("vehicle_api")

app = FastAPI(
    title="Vehicle Analytics API",
    description="Real-time & historical vehicle analytics API backed by PostgreSQL.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def fetch_all(query: str, params: tuple = ()) -> list[dict]:
    """Execute a read query and return rows as dictionaries."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(query, params)
            return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def fetch_one(query: str, params: tuple = ()) -> dict:
    """Execute a single-row read query and return a dictionary."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(query, params)
            row = cur.fetchone()
            return dict(row) if row else {}
    finally:
        conn.close()


@app.get("/")
def home():
    return {
        "message": "Vehicle Analytics API is running!",
        "docs": "/docs",
    }


@app.get("/api/health")
def health():
    db_connected = False
    db_error: Optional[str] = None
    try:
        row = fetch_one("SELECT COUNT(*) AS event_count FROM vehicle_events;")
        db_connected = True
        event_count = int(row.get("event_count", 0))
    except Exception as exc:
        event_count = 0
        db_error = str(exc)

    return {
        "status": "running",
        "database_connected": db_connected,
        "total_events": event_count,
        "database_error": db_error,
    }


@app.get("/api/counts")
def counts():
    try:
        row = fetch_one(
            """
            SELECT
                COUNT(*)::int AS total_vehicles,
                COUNT(*) FILTER (WHERE direction = 'inbound')::int AS inbound,
                COUNT(*) FILTER (WHERE direction = 'outbound')::int AS outbound,
                COUNT(*) FILTER (
                    WHERE event_timestamp >= NOW() - INTERVAL '1 hour'
                )::int AS last_hour,
                COUNT(*) FILTER (
                    WHERE event_timestamp >= CURRENT_DATE
                )::int AS today
            FROM vehicle_events;
            """
        )
        return row
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database error: {exc}")


@app.get("/api/vehicles")
def vehicles(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    color: Optional[str] = Query(None),
    vehicle_type: Optional[str] = Query(None),
    direction: Optional[str] = Query(None),
):
    conditions = []
    params: list = []

    if color:
        conditions.append("LOWER(vehicle_color) = LOWER(%s)")
        params.append(color)
    if vehicle_type:
        conditions.append("LOWER(vehicle_type) = LOWER(%s)")
        params.append(vehicle_type)
    if direction:
        conditions.append("LOWER(direction) = LOWER(%s)")
        params.append(direction)

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    params.extend([limit, offset])

    try:
        rows = fetch_all(
            f"""
            SELECT
                id,
                vehicle_id,
                vehicle_type,
                vehicle_color,
                direction,
                ROUND(COALESCE(confidence, 0)::numeric, 3)::float AS confidence,
                event_timestamp
            FROM vehicle_events
            {where_clause}
            ORDER BY event_timestamp DESC, id DESC
            LIMIT %s OFFSET %s;
            """,
            tuple(params),
        )
        return {"vehicles": rows, "count": len(rows)}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database error: {exc}")


@app.get("/api/colors")
def colors():
    try:
        rows = fetch_all(
            """
            SELECT
                vehicle_color AS color,
                COUNT(*)::int AS count
            FROM vehicle_events
            GROUP BY vehicle_color
            ORDER BY count DESC, vehicle_color ASC;
            """
        )
        return {"colors": rows}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database error: {exc}")


@app.get("/api/types")
def types():
    try:
        rows = fetch_all(
            """
            SELECT
                vehicle_type AS type,
                COUNT(*)::int AS count
            FROM vehicle_events
            GROUP BY vehicle_type
            ORDER BY count DESC, vehicle_type ASC;
            """
        )
        return {"types": rows}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database error: {exc}")


@app.get("/api/timeline")
def timeline(minutes: int = Query(60, ge=5, le=1440)):
    try:
        rows = fetch_all(
            """
            SELECT
                date_trunc('minute', event_timestamp) AS bucket,
                COUNT(*)::int AS count
            FROM vehicle_events
            WHERE event_timestamp >= NOW() - (%s || ' minutes')::interval
            GROUP BY bucket
            ORDER BY bucket ASC;
            """,
            (minutes,),
        )
        return {"timeline": rows}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database error: {exc}")


@app.get("/api/stream-config")
def stream_config():
    return {
        "rtsp_raw": settings.RTSP_URL,
        "rtsp_annotated": settings.ANNOTATED_RTSP_URL,
        "hls_annotated": f"{settings.HLS_BASE_URL}/annotated/index.m3u8",
        "hls_raw": f"{settings.HLS_BASE_URL}/traffic/index.m3u8",
        "webrtc_annotated": f"{settings.WEBRTC_BASE_URL}/annotated",
        "webrtc_raw": f"{settings.WEBRTC_BASE_URL}/traffic",
    }
