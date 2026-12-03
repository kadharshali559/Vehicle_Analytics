"""PostgreSQL database connection and asynchronous event writer."""

from __future__ import annotations

import logging
import queue
import sys
import threading
import time
from pathlib import Path
from typing import Optional

import psycopg2
from psycopg2.extras import RealDictCursor

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from config.settings import settings  # noqa: E402

logger = logging.getLogger(__name__)


def get_connection():
    """Create a new PostgreSQL database connection using project settings."""
    return psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        database=settings.DB_NAME,
        user=settings.DB_USER,
        password=settings.DB_PASSWORD,
        cursor_factory=RealDictCursor,
    )


class AsyncEventWriter:
    """
    Non-blocking background writer that inserts line-crossing vehicle events
    into PostgreSQL without stalling the real-time video inference loop.
    """

    INSERT_SQL = """
        INSERT INTO vehicle_events (
            vehicle_id, vehicle_type, vehicle_color, direction, confidence
        )
        VALUES (%s, %s, %s, %s, %s)
    """

    def __init__(self, max_queue_size: int = 1000) -> None:
        self._queue: queue.Queue[Optional[tuple]] = queue.Queue(
            maxsize=max_queue_size
        )
        self._stop_event = threading.Event()
        self._conn = None
        self._thread = threading.Thread(
            target=self._worker, name="AsyncDBWriter", daemon=True
        )
        self._thread.start()

    def enqueue(
        self,
        vehicle_id: int,
        vehicle_type: str,
        vehicle_color: str,
        direction: str,
        confidence: float,
    ) -> None:
        """Queue a vehicle crossing event for asynchronous DB insertion."""
        payload = (
            int(vehicle_id),
            str(vehicle_type),
            str(vehicle_color),
            str(direction),
            float(confidence),
        )
        try:
            self._queue.put_nowait(payload)
        except queue.Full:
            logger.warning("AsyncEventWriter queue full; dropping event %s", payload)

    def _ensure_connection(self):
        if self._conn is not None and self._conn.closed == 0:
            return self._conn
        self._conn = psycopg2.connect(
            host=settings.DB_HOST,
            port=settings.DB_PORT,
            database=settings.DB_NAME,
            user=settings.DB_USER,
            password=settings.DB_PASSWORD,
        )
        return self._conn

    def _worker(self) -> None:
        while not self._stop_event.is_set() or not self._queue.empty():
            try:
                item = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue

            if item is None:
                self._queue.task_done()
                break

            try:
                conn = self._ensure_connection()
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(self.INSERT_SQL, item)
            except Exception as exc:
                logger.error("Failed to insert vehicle event %s: %s", item, exc)
                if self._conn is not None:
                    try:
                        self._conn.close()
                    except Exception:
                        pass
                    self._conn = None
                time.sleep(1.0)
            finally:
                self._queue.task_done()

    def close(self, timeout: float = 5.0) -> None:
        """Flush pending events and shut down the background worker."""
        self._stop_event.set()
        try:
            self._queue.put_nowait(None)
        except queue.Full:
            pass
        self._thread.join(timeout=timeout)
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None
