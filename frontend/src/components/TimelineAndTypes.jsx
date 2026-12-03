import React from "react";
import { BarChart3, Layers } from "lucide-react";

export default function TimelineAndTypes({ timeline, types }) {
  const maxTimeline = Math.max(1, ...timeline.map((t) => t.count));
  const totalTypes = types.reduce((acc, item) => acc + item.count, 0);

  return (
    <div className="sub-grid">
      <div className="card">
        <div className="card-header">
          <div className="card-title">
            <BarChart3 size={18} color="#3b82f6" />
            <span>Crossing Rate (Last 60 Minutes)</span>
          </div>
          <span className="kpi-sub">{timeline.length} active minutes</span>
        </div>

        {timeline.length === 0 ? (
          <div className="empty-state">No recent timeline buckets available.</div>
        ) : (
          <div className="timeline-bars">
            {timeline.map((point) => {
              const heightPct = Math.max(
                6,
                Math.round((point.count / maxTimeline) * 100)
              );
              const labelTime = new Date(point.bucket).toLocaleTimeString([], {
                hour: "2-digit",
                minute: "2-digit",
              });
              return (
                <div
                  key={point.bucket}
                  className="timeline-col"
                  title={`${labelTime}: ${point.count} vehicles`}
                >
                  <div
                    className="timeline-bar"
                    style={{ height: `${heightPct}%` }}
                  />
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="card">
        <div className="card-header">
          <div className="card-title">
            <Layers size={18} color="#10b981" />
            <span>Vehicle Breakdown by Class</span>
          </div>
          <span className="kpi-sub">{totalTypes} total</span>
        </div>

        {types.length === 0 ? (
          <div className="empty-state">No vehicle types recorded yet.</div>
        ) : (
          <div className="breakdown-list">
            {types.map((item) => {
              const pct =
                totalTypes > 0 ? Math.round((item.count / totalTypes) * 100) : 0;
              return (
                <div key={item.type} className="breakdown-item">
                  <div className="breakdown-row">
                    <span style={{ textTransform: "capitalize", fontWeight: 500 }}>
                      {item.type}
                    </span>
                    <span>
                      <strong>{item.count}</strong>{" "}
                      <span className="kpi-sub">({pct}%)</span>
                    </span>
                  </div>
                  <div className="bar-track">
                    <div
                      className="bar-fill"
                      style={{ width: `${pct}%`, backgroundColor: "#10b981" }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
