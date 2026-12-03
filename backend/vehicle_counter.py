"""Vehicle line-crossing counter with direction detection and deduplication."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class CrossingEvent:
    """Represents a single line-crossing event for a tracked vehicle."""

    vehicle_id: int
    direction: str  # "inbound" (top -> bottom) or "outbound" (bottom -> top)


class VehicleCounter:
    """
    Tracks vehicle center coordinates across frames and triggers a single
    count event when a unique track ID crosses the virtual counting line.
    """

    def __init__(self, line_y: int) -> None:
        """
        Args:
            line_y: Y-coordinate (pixels) of the horizontal virtual counting line.
        """
        self.line_y = int(line_y)
        self.counted_ids: set[int] = set()
        self.previous_positions: dict[int, int] = {}
        self.total_count: int = 0
        self.inbound_count: int = 0
        self.outbound_count: int = 0

    def update(
        self, track_id: Optional[int], center_x: int, center_y: int
    ) -> Optional[CrossingEvent]:
        """
        Evaluate whether a tracked vehicle crossed the virtual line.

        Returns:
            CrossingEvent if the vehicle crossed the line for the first time,
            otherwise None.
        """
        if track_id is None:
            return None

        tid = int(track_id)

        # Already counted -> keep updating position, never double-count
        if tid in self.counted_ids:
            self.previous_positions[tid] = center_y
            return None

        if tid not in self.previous_positions:
            self.previous_positions[tid] = center_y
            return None

        prev_y = self.previous_positions[tid]
        direction: Optional[str] = None

        if prev_y < self.line_y <= center_y:
            direction = "inbound"
            self.inbound_count += 1
        elif prev_y > self.line_y >= center_y:
            direction = "outbound"
            self.outbound_count += 1

        self.previous_positions[tid] = center_y

        if direction is not None:
            self.counted_ids.add(tid)
            self.total_count += 1
            return CrossingEvent(vehicle_id=tid, direction=direction)

        return None

    def get_count(self) -> int:
        """Return total unique vehicles that have crossed the counting line."""
        return self.total_count
