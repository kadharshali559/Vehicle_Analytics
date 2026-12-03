import os
import queue
import threading
from pathlib import Path
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def get_conn():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("DB_NAME", "vehicle_analytics"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "postgres"),
        connect_timeout=3,
        cursor_factory=RealDictCursor,
    )


class EventLogger:
    """Writes vehicle crossing events to PostgreSQL in a background thread."""

    def __init__(self):
        self.q = queue.Queue(maxsize=500)
        self.running = True
        self.conn = None
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def log(self, vehicle_id, vehicle_type, color, direction):
        try:
            self.q.put_nowait((int(vehicle_id), vehicle_type, color, direction))
        except queue.Full:
            pass

    def _run(self):
        sql = """
            INSERT INTO vehicle_events (vehicle_id, vehicle_type, color, direction)
            VALUES (%s, %s, %s, %s)
        """
        while self.running or not self.q.empty():
            try:
                item = self.q.get(timeout=0.5)
            except queue.Empty:
                continue

            if item is None:
                self.q.task_done()
                break

            try:
                if self.conn is None or self.conn.closed:
                    self.conn = get_conn()
                with self.conn:
                    with self.conn.cursor() as cur:
                        cur.execute(sql, item)
            except Exception as err:
                print(f"[db] insert failed: {err}")
                if self.conn:
                    try:
                        self.conn.close()
                    except Exception:
                        pass
                    self.conn = None
            finally:
                self.q.task_done()

    def close(self):
        self.running = False
        try:
            self.q.put_nowait(None)
        except queue.Full:
            pass
        self.thread.join(timeout=3)
        if self.conn:
            try:
                self.conn.close()
            except Exception:
                pass
