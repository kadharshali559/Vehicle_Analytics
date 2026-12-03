import os
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from backend.db import get_conn

NO_DB = os.getenv("NO_DB", "").lower() in ("1", "true", "yes")
MEMORY_LOCK = threading.Lock()
MEMORY_EVENTS = []
NEXT_MEMORY_ID = 1


class EventIn(BaseModel):
    vehicle_id: int
    vehicle_type: str
    color: str
    direction: str


def _memory_summary():
    with MEMORY_LOCK:
        rows = list(MEMORY_EVENTS)
    inbound = sum(1 for r in rows if r["direction"] == "inbound")
    outbound = sum(1 for r in rows if r["direction"] == "outbound")

    color_counts = {}
    type_counts = {}
    for r in rows:
        color_counts[r["color"]] = color_counts.get(r["color"], 0) + 1
        type_counts[r["vehicle_type"]] = type_counts.get(r["vehicle_type"], 0) + 1

    by_color = sorted(
        [{"color": k, "count": v} for k, v in color_counts.items()],
        key=lambda x: x["count"],
        reverse=True,
    )
    by_type = sorted(
        [{"vehicle_type": k, "count": v} for k, v in type_counts.items()],
        key=lambda x: x["count"],
        reverse=True,
    )
    return {
        "total": len(rows),
        "inbound": inbound,
        "outbound": outbound,
        "by_color": by_color,
        "by_type": by_type,
        "hls_url": os.getenv("HLS_URL", "http://localhost:8888/annotated/index.m3u8"),
    }

app = FastAPI(title="Vehicle Analytics API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    if NO_DB:
        with MEMORY_LOCK:
            count = len(MEMORY_EVENTS)
        return {"ok": True, "db": "in-memory", "events": count}
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS count FROM vehicle_events")
            row = cur.fetchone()
        conn.close()
        return {"ok": True, "db": "connected", "events": row["count"]}
    except Exception as err:
        return {"ok": False, "db": "disconnected", "error": str(err)}


@app.get("/api/summary")
def summary():
    if NO_DB:
        return _memory_summary()
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    COUNT(*)::int AS total,
                    COUNT(*) FILTER (WHERE direction = 'inbound')::int AS inbound,
                    COUNT(*) FILTER (WHERE direction = 'outbound')::int AS outbound
                FROM vehicle_events
                """
            )
            totals = dict(cur.fetchone())

            cur.execute(
                """
                SELECT color, COUNT(*)::int AS count
                FROM vehicle_events
                GROUP BY color
                ORDER BY count DESC
                """
            )
            by_color = [dict(r) for r in cur.fetchall()]

            cur.execute(
                """
                SELECT vehicle_type, COUNT(*)::int AS count
                FROM vehicle_events
                GROUP BY vehicle_type
                ORDER BY count DESC
                """
            )
            by_type = [dict(r) for r in cur.fetchall()]
        conn.close()

        return {
            "total": totals["total"],
            "inbound": totals["inbound"],
            "outbound": totals["outbound"],
            "by_color": by_color,
            "by_type": by_type,
            "hls_url": os.getenv("HLS_URL", "http://localhost:8888/annotated/index.m3u8"),
        }
    except Exception as err:
        raise HTTPException(status_code=500, detail=str(err))


@app.post("/api/events")
def create_event(event: EventIn):
    global NEXT_MEMORY_ID
    with MEMORY_LOCK:
        row = {
            "id": NEXT_MEMORY_ID,
            "vehicle_id": event.vehicle_id,
            "vehicle_type": event.vehicle_type,
            "color": event.color,
            "direction": event.direction,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        NEXT_MEMORY_ID += 1
        MEMORY_EVENTS.append(row)
        if len(MEMORY_EVENTS) > 5000:
            del MEMORY_EVENTS[: len(MEMORY_EVENTS) - 5000]
    return {"ok": True, "event": row}


@app.get("/api/events")
def events(limit: int = 30, color: str = "", direction: str = ""):
    capped_limit = min(max(limit, 1), 200)
    if NO_DB:
        with MEMORY_LOCK:
            rows = list(reversed(MEMORY_EVENTS))
        if color:
            rows = [r for r in rows if r["color"].lower() == color.lower()]
        if direction:
            rows = [r for r in rows if r["direction"].lower() == direction.lower()]
        return {"events": rows[:capped_limit]}

    where = []
    params = []
    if color:
        where.append("LOWER(color) = LOWER(%s)")
        params.append(color)
    if direction:
        where.append("LOWER(direction) = LOWER(%s)")
        params.append(direction)

    where_sql = f"WHERE {' AND '.join(where)}" if where else ""
    params.append(capped_limit)

    try:
        conn = get_conn()
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT id, vehicle_id, vehicle_type, color, direction, timestamp
                FROM vehicle_events
                {where_sql}
                ORDER BY timestamp DESC, id DESC
                LIMIT %s
                """,
                tuple(params),
            )
            rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        return {"events": rows}
    except Exception as err:
        raise HTTPException(status_code=500, detail=str(err))
