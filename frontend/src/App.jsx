import { useEffect, useRef, useState } from "react";
import Hls from "hls.js";

const API_URL = import.meta.env.VITE_API_URL || "";

export default function App() {
  const [health, setHealth] = useState(null);
  const [summary, setSummary] = useState({
    total: 0,
    inbound: 0,
    outbound: 0,
    by_color: [],
    by_type: [],
    hls_url: "http://localhost:8888/annotated/index.m3u8",
  });
  const [events, setEvents] = useState([]);
  const [colorFilter, setColorFilter] = useState("");
  const [directionFilter, setDirectionFilter] = useState("");
  const [streamMode, setStreamMode] = useState("annotated");
  const [streamOffline, setStreamOffline] = useState(false);
  const [error, setError] = useState("");

  const videoRef = useRef(null);

  async function loadData() {
    try {
      const params = new URLSearchParams({ limit: "25" });
      if (colorFilter) params.set("color", colorFilter);
      if (directionFilter) params.set("direction", directionFilter);

      const [healthRes, summaryRes, eventsRes] = await Promise.all([
        fetch(`${API_URL}/api/health`),
        fetch(`${API_URL}/api/summary`),
        fetch(`${API_URL}/api/events?${params}`),
      ]);

      const healthData = await healthRes.json();
      setHealth(healthData);

      if (!healthData.ok) {
        setError(healthData.error || "Database not connected");
        return;
      }

      setError("");
      if (summaryRes.ok) setSummary(await summaryRes.json());
      if (eventsRes.ok) {
        const data = await eventsRes.json();
        setEvents(data.events || []);
      }
    } catch (err) {
      setHealth(null);
      setError("Could not reach backend API on port 8000.");
    }
  }

  useEffect(() => {
    loadData();
    const id = setInterval(loadData, 2000);
    return () => clearInterval(id);
  }, [colorFilter, directionFilter]);

  const activeStreamUrl =
    streamMode === "annotated"
      ? summary.hls_url
      : "http://localhost:8888/traffic/index.m3u8";

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    setStreamOffline(false);
    let hls;

    if (Hls.isSupported()) {
      hls = new Hls({ lowLatencyMode: true });
      hls.loadSource(activeStreamUrl);
      hls.attachMedia(video);
      hls.on(Hls.Events.MANIFEST_PARSED, () => {
        video.play().catch(() => {});
      });
      hls.on(Hls.Events.ERROR, (_, data) => {
        if (data.fatal) setStreamOffline(true);
      });
    } else if (video.canPlayType("application/vnd.apple.mpegurl")) {
      video.src = activeStreamUrl;
    }

    return () => {
      if (hls) hls.destroy();
    };
  }, [activeStreamUrl]);

  const maxColorCount = Math.max(1, ...summary.by_color.map((c) => c.count));
  const topColor = summary.by_color[0]?.color || "-";

  return (
    <div className="page">
      <header className="topbar">
        <div>
          <h1>Vehicle Analytics Dashboard</h1>
          <p className="subtitle">Live RTSP traffic detection and counting</p>
        </div>
        <div className="status-group">
          <span className={`badge ${health?.ok ? "ok" : "bad"}`}>
            {health?.db === "in-memory"
              ? "In-Memory Mode"
              : health?.ok
                ? "DB Connected"
                : "DB Disconnected"}
          </span>
          <button className="btn" onClick={loadData}>
            Refresh
          </button>
        </div>
      </header>

      {error && <div className="alert">{error}</div>}

      <section className="cards">
        <div className="card">
          <div className="label">Total Crossed</div>
          <div className="value">{summary.total}</div>
        </div>
        <div className="card">
          <div className="label">Inbound</div>
          <div className="value">{summary.inbound}</div>
        </div>
        <div className="card">
          <div className="label">Outbound</div>
          <div className="value">{summary.outbound}</div>
        </div>
        <div className="card">
          <div className="label">Top Color</div>
          <div className="value">{topColor}</div>
        </div>
      </section>

      <section className="grid-two">
        <div className="panel">
          <div className="panel-head">
            <h2>Live Stream</h2>
            <div className="tabs">
              <button
                className={streamMode === "annotated" ? "active" : ""}
                onClick={() => setStreamMode("annotated")}
              >
                Annotated
              </button>
              <button
                className={streamMode === "raw" ? "active" : ""}
                onClick={() => setStreamMode("raw")}
              >
                Raw
              </button>
            </div>
          </div>
          <div className="video-box">
            <video ref={videoRef} controls muted autoPlay playsInline />
            {streamOffline && (
              <div className="video-msg">
                Stream not active ({activeStreamUrl})
              </div>
            )}
          </div>
        </div>

        <div className="panel">
          <h2>Vehicles by Color</h2>
          {summary.by_color.length === 0 ? (
            <p className="muted">No vehicles logged yet.</p>
          ) : (
            <div className="bars">
              {summary.by_color.map((item) => (
                <div className="bar-row" key={item.color}>
                  <span>{item.color}</span>
                  <div className="bar-track">
                    <div
                      className="bar-fill"
                      style={{ width: `${(item.count / maxColorCount) * 100}%` }}
                    />
                  </div>
                  <strong>{item.count}</strong>
                </div>
              ))}
            </div>
          )}

          <h2 style={{ marginTop: "24px" }}>Vehicles by Type</h2>
          {summary.by_type.length === 0 ? (
            <p className="muted">No type breakdown yet.</p>
          ) : (
            <div className="type-list">
              {summary.by_type.map((item) => (
                <span className="chip" key={item.vehicle_type}>
                  {item.vehicle_type}: {item.count}
                </span>
              ))}
            </div>
          )}
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>Recent Detections</h2>
          <div className="filters">
            <select
              value={colorFilter}
              onChange={(e) => setColorFilter(e.target.value)}
            >
              <option value="">All Colors</option>
              {summary.by_color.map((c) => (
                <option key={c.color} value={c.color}>
                  {c.color}
                </option>
              ))}
            </select>
            <select
              value={directionFilter}
              onChange={(e) => setDirectionFilter(e.target.value)}
            >
              <option value="">All Directions</option>
              <option value="inbound">Inbound</option>
              <option value="outbound">Outbound</option>
            </select>
          </div>
        </div>

        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Track ID</th>
              <th>Type</th>
              <th>Color</th>
              <th>Direction</th>
              <th>Time</th>
            </tr>
          </thead>
          <tbody>
            {events.length === 0 ? (
              <tr>
                <td colSpan="6" className="muted">
                  Waiting for vehicle crossings...
                </td>
              </tr>
            ) : (
              events.map((row) => (
                <tr key={row.id}>
                  <td>{row.id}</td>
                  <td>#{row.vehicle_id}</td>
                  <td>{row.vehicle_type}</td>
                  <td>{row.color}</td>
                  <td>{row.direction}</td>
                  <td>{new Date(row.timestamp).toLocaleTimeString()}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </section>
    </div>
  );
}
