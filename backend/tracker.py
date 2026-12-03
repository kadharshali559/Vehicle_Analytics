from collections import defaultdict


class VehicleTracker:
    def __init__(self):
        self.vehicle_history = defaultdict(list)

    def update(self, track_ids):
        """
        Store the tracking IDs detected in the current frame.
        """

        if track_ids is None:
            return []

        current_ids = []

        for vehicle_id in track_ids:
            vehicle_id = int(vehicle_id)

            if vehicle_id not in current_ids:
                current_ids.append(vehicle_id)

            self.vehicle_history[vehicle_id].append(True)

        return current_ids

    def get_total_tracked(self):
        return len(self.vehicle_history)