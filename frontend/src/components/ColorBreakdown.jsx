import React from "react";
import { Palette } from "lucide-react";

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

export default function ColorBreakdown({ colors }) {
  const total = colors.reduce((acc, item) => acc + item.count, 0);

  return (
    <div className="card">
      <div className="card-header">
        <div className="card-title">
          <Palette size={18} color="#3b82f6" />
          <span>Vehicle Breakdown by Color</span>
        </div>
        <span className="kpi-sub">{total} total classified</span>
      </div>

      {colors.length === 0 ? (
        <div className="empty-state">
          No color classifications recorded yet. Start the vision pipeline to
          populate PostgreSQL.
        </div>
      ) : (
        <div className="breakdown-list">
          {colors.map((item) => {
            const pct = total > 0 ? Math.round((item.count / total) * 100) : 0;
            const hex = COLOR_HEX[item.color] || "#6366f1";
            return (
              <div key={item.color} className="breakdown-item">
                <div className="breakdown-row">
                  <span className="swatch-label">
                    <span className="swatch" style={{ backgroundColor: hex }} />
                    {item.color}
                  </span>
                  <span>
                    <strong>{item.count}</strong>{" "}
                    <span className="kpi-sub">({pct}%)</span>
                  </span>
                </div>
                <div className="bar-track">
                  <div
                    className="bar-fill"
                    style={{
                      width: `${pct}%`,
                      backgroundColor: hex === "#1f2937" ? "#4b5563" : hex,
                    }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
