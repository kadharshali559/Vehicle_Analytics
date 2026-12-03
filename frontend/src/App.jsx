import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";
import MetricsPanel from "./components/MetricsPanel.jsx";
import LiveStreamPlayer from "./components/LiveStreamPlayer.jsx";
import ColorBreakdown from "./components/ColorBreakdown.jsx";
import TimelineAndTypes from "./components/TimelineAndTypes.jsx";
import EventsTable from "./components/EventsTable.jsx";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

export default function App() {
  const [health, setHealth] = useState(null);
  const [counts, setCounts] = useState(null);
  const [colors, setColors] = useState([]);
  const [types, setTypes] = useState([]);
  const [timeline, setTimeline] = useState([]);
  const [events, setEvents] = useState([]);
  const [streamConfig, setStreamConfig] = useState(null);
  const [colorFilter, setColorFilter] = useState("");
  const [directionFilter, setDirectionFilter] = useState("");
  const [lastUpdated, setLastUpdated] = useState(null);
  const [apiError, setApiError] = useState(null);

  const fetchDashboardData = useCallback(async () => {
    try {
      const queryParams = new URLSearchParams({ limit: "30" });
      if (colorFilter) queryParams.set("color", colorFilter);
      if (directionFilter) queryParams.set("direction", directionFilter);

      const [
        healthRes,
        countsRes,
        colorsRes,
        typesRes,
        timelineRes,
        vehiclesRes,
        streamRes,
      ] = await Promise.all([
        fetch(`${API_BASE}/api/health`),
        fetch(`${API_BASE}/api/counts`),
        fetch(`${API_BASE}/api/colors`),
        fetch(`${API_BASE}/api/types`),
        fetch(`${API_BASE}/api/timeline?minutes=60`),
        fetch(`${API_BASE}/api/vehicles?${queryParams.toString()}`),
        fetch(`${API_BASE}/api/stream-config`),
      ]);

      const healthJson = await healthRes.json();
      setHealth(healthJson);

      if (streamRes.ok) {
        setStreamConfig(await streamRes.json());
      }

      if (!healthJson.database_connected) {
        setApiError(
          `Backend API is running, but PostgreSQL is not reachable: ${
            healthJson.database_error || "Check DB credentials and schema."
          }`
        );
        return;
      }

      setApiError(null);
      if (countsRes.ok) setCounts(await countsRes.json());
      if (colorsRes.ok) setColors((await colorsRes.json()).colors || []);
      if (typesRes.ok) setTypes((await typesRes.json()).types || []);
      if (timelineRes.ok) setTimeline((await timelineRes.json()).timeline || []);
      if (vehiclesRes.ok) setEvents((await vehiclesRes.json()).vehicles || []);
      setLastUpdated(new Date().toLocaleTimeString());
    } catch (err) {
      setHealth(null);
      setApiError(
        `Cannot connect to FastAPI backend (${err.message}). Ensure uvicorn backend.main:app is running on port 8000.`
      );
    }
  }, [colorFilter, directionFilter]);

  useEffect(() => {
    fetchDashboardData();
    const timer = setInterval(fetchDashboardData, 2000);
    return () => clearInterval(timer);
  }, [fetchDashboardData]);

  const topColor = colors.length > 0 ? colors[0].color : null;
  const topType = types.length > 0 ? types[0].type : null;
  const availableColors = colors.map((c) => c.color);

  return (
    <div className="app-shell">
      <header className="header">
        <div className="brand">
          <h1>Real-Time Vehicle Analytics Dashboard</h1>
          <p>
            MediaMTX RTSP Ingestion • Vision Inference & Tracking • PostgreSQL
            Analytics
          </p>
        </div>

        <div className="status-bar">
          <span className={`pill ${health ? "ok" : "err"}`}>
            <span className="dot" />
            API: {health ? "Online" : "Offline"}
          </span>
          <span className={`pill ${health?.database_connected ? "ok" : "err"}`}>
            <span className="dot" />
            PostgreSQL:{" "}
            {health?.database_connected ? "Connected" : "Disconnected"}
          </span>
          {lastUpdated && (
            <span className="kpi-sub">Synced: {lastUpdated}</span>
          )}
          <button type="button" className="btn" onClick={fetchDashboardData}>
            <RefreshCw size={14} /> Refresh
          </button>
        </div>
      </header>

      {apiError && (
        <div className="alert-banner">
          <AlertTriangle size={18} />
          <span>{apiError}</span>
        </div>
      )}

      <MetricsPanel counts={counts} topColor={topColor} topType={topType} />

      <div className="main-grid">
        <LiveStreamPlayer streamConfig={streamConfig} />
        <ColorBreakdown colors={colors} />
      </div>

      <TimelineAndTypes timeline={timeline} types={types} />

      <EventsTable
        events={events}
        colorFilter={colorFilter}
        setColorFilter={setColorFilter}
        directionFilter={directionFilter}
        setDirectionFilter={setDirectionFilter}
        availableColors={availableColors}
      />
    </div>
  );
}
