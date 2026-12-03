import React from "react";
import { Database } from "lucide-react";

const COLOR_HEX = {
  Black: "#1f2937",
  White: "#f9fafb",
  "Gray/Silver": "#9ca3af",
  Red: "#ef4444",
  Blue: "#3b82f6",
  Green: "#10b981",
  Yellow: "#eab308",
  Unknown: "#6b7280",
};

export default function EventsTable({
  events,
  colorFilter,
  setColorFilter,
  directionFilter,
  setDirectionFilter,
  availableColors,
}) {
  return (
    <div className="card">
      <div className="card-header">
        <div className="card-title">
          <Database size={18} color="#f59e0b" />
          <span>Recent Detection Events (PostgreSQL)</span>
        </div>

        <div className="filters-row">
          <select
            className="select-input"
            value={colorFilter}
            onChange={(e) => setColorFilter(e.target.value)}
          >
            <option value="">All Colors</option>
            {availableColors.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>

          <select
            className="select-input"
            value={directionFilter}
            onChange={(e) => setDirectionFilter(e.target.value)}
          >
            <option value="">All Directions</option>
            <option value="inbound">Inbound</option>
            <option value="outbound">Outbound</option>
          </select>
        </div>
      </div>

      {events.length === 0 ? (
        <div className="empty-state">
          No matching vehicle crossing events found in PostgreSQL.
        </div>
      ) : (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Event ID</th>
                <th>Track ID</th>
                <th>Vehicle Type</th>
                <th>Color</th>
                <th>Direction</th>
                <th>Confidence</th>
                <th>Timestamp</th>
              </tr>
            </thead>
            <tbody>
              {events.map((ev) => (
                <tr key={ev.id}>
                  <td>#{ev.id}</td>
                  <td>
                    <strong>{ev.vehicle_id}</strong>
                  </td>
                  <td style={{ textTransform: "capitalize" }}>
                    {ev.vehicle_type}
                  </td>
                  <td>
                    <span className="badge">
                      <span
                        className="swatch"
                        style={{
                          backgroundColor:
                            COLOR_HEX[ev.vehicle_color] || "#6b7280",
                        }}
                      />
                      {ev.vehicle_color}
                    </span>
                  </td>
                  <td>
                    <span className={`badge ${ev.direction}`}>
                      {ev.direction}
                    </span>
                  </td>
                  <td>
                    {ev.confidence != null
                      ? `${Math.round(ev.confidence * 100)}%`
                      : "—"}
                  </td>
                  <td className="kpi-sub">
                    {ev.event_timestamp
                      ? new Date(ev.event_timestamp).toLocaleString()
                      : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
