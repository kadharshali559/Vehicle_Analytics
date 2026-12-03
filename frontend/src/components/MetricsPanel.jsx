import React from "react";
import { Activity, ArrowDownLeft, ArrowUpRight, Car, Clock } from "lucide-react";

export default function MetricsPanel({ counts, topColor, topType }) {
  const cards = [
    {
      label: "Total Vehicles Crossed",
      value: counts?.total_vehicles ?? 0,
      sub: `Today: ${counts?.today ?? 0}`,
      icon: Car,
      accent: "#10b981",
    },
    {
      label: "Inbound Traffic",
      value: counts?.inbound ?? 0,
      sub: "Top-to-bottom crossings",
      icon: ArrowDownLeft,
      accent: "#3b82f6",
    },
    {
      label: "Outbound Traffic",
      value: counts?.outbound ?? 0,
      sub: "Bottom-to-top crossings",
      icon: ArrowUpRight,
      accent: "#8b5cf6",
    },
    {
      label: "Last 60 Minutes",
      value: counts?.last_hour ?? 0,
      sub: topColor ? `Top color: ${topColor}` : "No detections yet",
      icon: Clock,
      accent: "#f59e0b",
    },
    {
      label: "Dominant Vehicle Type",
      value: topType ? topType.toUpperCase() : "—",
      sub: "Primary nvinfer / YOLO class",
      icon: Activity,
      accent: "#ec4899",
    },
  ];

  return (
    <div className="kpi-grid">
      {cards.map((item) => {
        const Icon = item.icon;
        return (
          <div key={item.label} className="card kpi-card">
            <div className="kpi-head">
              <span>{item.label}</span>
              <Icon size={16} color={item.accent} />
            </div>
            <div className="kpi-value">{item.value}</div>
            <div className="kpi-sub">{item.sub}</div>
          </div>
        );
      })}
    </div>
  );
}
