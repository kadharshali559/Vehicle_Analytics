"""Unit and API tests for the Real-Time Vehicle Analytics pipeline."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.color_classifier import classify_vehicle_color  # noqa: E402
from backend.database import AsyncEventWriter  # noqa: E402
from backend.main import (  # noqa: E402
    app,
    colors,
    counts,
    health,
    home,
    stream_config,
    timeline,
    types,
    vehicles,
)
from backend.tracker import VehicleTracker  # noqa: E402
from backend.vehicle_counter import CrossingEvent, VehicleCounter  # noqa: E402


class TestVehicleCounter(unittest.TestCase):
    """Tests for virtual line-crossing detection, direction, and deduplication."""

    def test_inbound_crossing_and_deduplication(self) -> None:
        counter = VehicleCounter(line_y=400)
        self.assertIsNone(counter.update(1, 500, 350))
        event = counter.update(1, 500, 410)
        self.assertEqual(event, CrossingEvent(vehicle_id=1, direction="inbound"))
        self.assertEqual(counter.get_count(), 1)
        self.assertEqual(counter.inbound_count, 1)
        self.assertEqual(counter.outbound_count, 0)

        # Crossing again or oscillating must not double-count the same track ID
        self.assertIsNone(counter.update(1, 500, 390))
        self.assertIsNone(counter.update(1, 500, 420))
        self.assertEqual(counter.get_count(), 1)

    def test_outbound_crossing(self) -> None:
        counter = VehicleCounter(line_y=400)
        self.assertIsNone(counter.update(7, 300, 450))
        event = counter.update(7, 300, 380)
        self.assertEqual(event, CrossingEvent(vehicle_id=7, direction="outbound"))
        self.assertEqual(counter.outbound_count, 1)
        self.assertEqual(counter.inbound_count, 0)

    def test_none_track_id_ignored(self) -> None:
        counter = VehicleCounter(line_y=400)
        self.assertIsNone(counter.update(None, 100, 350))
        self.assertIsNone(counter.update(None, 100, 450))
        self.assertEqual(counter.get_count(), 0)


class TestVehicleTracker(unittest.TestCase):
    """Tests for track ID aggregation."""

    def test_tracks_unique_ids(self) -> None:
        tracker = VehicleTracker()
        self.assertEqual(tracker.update(None), [])
        self.assertEqual(tracker.update([1, 2, 1]), [1, 2])
        self.assertEqual(tracker.update([2, 3]), [2, 3])
        self.assertEqual(tracker.get_total_tracked(), 3)


class TestColorClassifier(unittest.TestCase):
    """Tests for center-crop HSV vehicle color classification."""

    @staticmethod
    def _solid_crop(bgr: tuple[int, int, int]) -> np.ndarray:
        crop = np.zeros((64, 64, 3), dtype=np.uint8)
        crop[:, :] = bgr
        return crop

    def test_primary_colors(self) -> None:
        self.assertEqual(classify_vehicle_color(self._solid_crop((0, 0, 220))), "Red")
        self.assertEqual(classify_vehicle_color(self._solid_crop((220, 0, 0))), "Blue")
        self.assertEqual(classify_vehicle_color(self._solid_crop((0, 200, 0))), "Green")
        self.assertEqual(classify_vehicle_color(self._solid_crop((0, 230, 230))), "Yellow")
        self.assertEqual(classify_vehicle_color(self._solid_crop((245, 245, 245))), "White")
        self.assertEqual(classify_vehicle_color(self._solid_crop((15, 15, 15))), "Black")
        self.assertEqual(
            classify_vehicle_color(self._solid_crop((120, 120, 120))), "Gray/Silver"
        )

    def test_invalid_or_tiny_crop_returns_unknown(self) -> None:
        self.assertEqual(classify_vehicle_color(np.empty((0, 0, 3), dtype=np.uint8)), "Unknown")
        self.assertEqual(classify_vehicle_color(np.zeros((4, 4, 3), dtype=np.uint8)), "Unknown")


class TestAsyncEventWriter(unittest.TestCase):
    """Tests for AsyncEventWriter background queue flushing."""

    def test_enqueues_and_inserts_event(self) -> None:
        mock_conn = MagicMock()
        mock_conn.closed = 0
        mock_cursor = MagicMock()
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

        with patch("backend.database.psycopg2.connect", return_value=mock_conn):
            writer = AsyncEventWriter(max_queue_size=10)
            writer.enqueue(
                vehicle_id=42,
                vehicle_type="car",
                vehicle_color="Red",
                direction="inbound",
                confidence=0.91,
            )
            writer.close(timeout=2.0)

        mock_cursor.execute.assert_called_once()
        args = mock_cursor.execute.call_args[0]
        self.assertIn("INSERT INTO vehicle_events", args[0])
        self.assertEqual(args[1], (42, "car", "Red", "inbound", 0.91))


class TestFastAPIEndpoints(unittest.TestCase):
    """Tests for FastAPI route registration and endpoint handlers with mocked DB."""

    def test_routes_registered(self) -> None:
        paths = {route.path for route in app.routes}
        for expected in (
            "/",
            "/api/health",
            "/api/counts",
            "/api/vehicles",
            "/api/colors",
            "/api/types",
            "/api/timeline",
            "/api/stream-config",
        ):
            self.assertIn(expected, paths)

    def test_home_and_stream_config(self) -> None:
        res_home = home()
        self.assertIn("Vehicle Analytics API", res_home["message"])

        res_stream = stream_config()
        self.assertIn("hls_annotated", res_stream)
        self.assertIn("webrtc_annotated", res_stream)

    def test_health_and_analytics_endpoints(self) -> None:
        with patch("backend.main.fetch_one") as mock_one, patch(
            "backend.main.fetch_all"
        ) as mock_all:
            mock_one.side_effect = [
                {"event_count": 12},
                {
                    "total_vehicles": 12,
                    "inbound": 7,
                    "outbound": 5,
                    "last_hour": 12,
                    "today": 12,
                },
            ]
            mock_all.side_effect = [
                [{"color": "White", "count": 6}],
                [{"type": "car", "count": 10}],
                [{"bucket": "2026-12-04T01:00:00+00:00", "count": 4}],
                [
                    {
                        "id": 1,
                        "vehicle_id": 101,
                        "vehicle_type": "car",
                        "vehicle_color": "White",
                        "direction": "inbound",
                        "confidence": 0.89,
                        "event_timestamp": "2026-12-04T01:00:00+00:00",
                    }
                ],
            ]

            res_health = health()
            self.assertTrue(res_health["database_connected"])
            self.assertEqual(res_health["total_events"], 12)

            res_counts = counts()
            self.assertEqual(res_counts["inbound"], 7)

            res_colors = colors()
            self.assertEqual(res_colors["colors"][0]["color"], "White")

            res_types = types()
            self.assertEqual(res_types["types"][0]["type"], "car")

            res_timeline = timeline(minutes=60)
            self.assertEqual(len(res_timeline["timeline"]), 1)

            res_vehicles = vehicles(
                limit=50,
                offset=0,
                color="White",
                vehicle_type=None,
                direction="inbound",
            )
            self.assertEqual(res_vehicles["count"], 1)
            sql_executed = mock_all.call_args_list[-1][0][0]
            self.assertIn("LOWER(vehicle_color) = LOWER(%s)", sql_executed)
            self.assertIn("LOWER(direction) = LOWER(%s)", sql_executed)


if __name__ == "__main__":
    unittest.main()
