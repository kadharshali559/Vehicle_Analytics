import React, { useEffect, useRef, useState } from "react";
import Hls from "hls.js";
import { Radio, RefreshCw, VideoOff } from "lucide-react";

export default function LiveStreamPlayer({ streamConfig }) {
  const videoRef = useRef(null);
  const [sourceMode, setSourceMode] = useState("annotated"); // "annotated" | "raw"
  const [protocol, setProtocol] = useState("hls"); // "hls" | "webrtc"
  const [streamError, setStreamError] = useState(null);
  const [retryKey, setRetryKey] = useState(0);

  const hlsUrl =
    sourceMode === "annotated"
      ? streamConfig?.hls_annotated || "http://localhost:8888/annotated/index.m3u8"
      : streamConfig?.hls_raw || "http://localhost:8888/traffic/index.m3u8";

  const webrtcUrl =
    sourceMode === "annotated"
      ? streamConfig?.webrtc_annotated || "http://localhost:8889/annotated"
      : streamConfig?.webrtc_raw || "http://localhost:8889/traffic";

  useEffect(() => {
    if (protocol !== "hls") {
      setStreamError(null);
      return;
    }

    const video = videoRef.current;
    if (!video) return;

    setStreamError(null);
    let hls = null;

    if (Hls.isSupported()) {
      hls = new Hls({
        lowLatencyMode: true,
        liveSyncDurationCount: 2,
      });
      hls.loadSource(hlsUrl);
      hls.attachMedia(video);
      hls.on(Hls.Events.MANIFEST_PARSED, () => {
        video.play().catch(() => {});
      });
      hls.on(Hls.Events.ERROR, (_event, data) => {
        if (data.fatal) {
          setStreamError(
            `Live HLS stream unavailable at ${hlsUrl}. Ensure MediaMTX and the inference pipeline are running.`
          );
        }
      });
    } else if (video.canPlayType("application/vnd.apple.mpegurl")) {
      video.src = hlsUrl;
      video.play().catch(() => {});
    } else {
      setStreamError("HLS playback is not supported in this browser.");
    }

    return () => {
      if (hls) {
        hls.destroy();
      }
    };
  }, [hlsUrl, protocol, retryKey]);

  return (
    <div className="card">
      <div className="card-header">
        <div className="card-title">
          <Radio size={18} color="#10b981" />
          <span>Live Video Stream (MediaMTX)</span>
        </div>

        <div className="filters-row">
          <button
            type="button"
            className={`btn ${sourceMode === "annotated" ? "active" : ""}`}
            onClick={() => setSourceMode("annotated")}
          >
            Annotated (Boxes)
          </button>
          <button
            type="button"
            className={`btn ${sourceMode === "raw" ? "active" : ""}`}
            onClick={() => setSourceMode("raw")}
          >
            Raw Camera
          </button>
          <button
            type="button"
            className={`btn ${protocol === "hls" ? "active" : ""}`}
            onClick={() => setProtocol("hls")}
          >
            HLS
          </button>
          <button
            type="button"
            className={`btn ${protocol === "webrtc" ? "active" : ""}`}
            onClick={() => setProtocol("webrtc")}
          >
            WebRTC
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => setRetryKey((k) => k + 1)}
            title="Reconnect stream"
          >
            <RefreshCw size={14} />
          </button>
        </div>
      </div>

      <div className="video-wrapper">
        {protocol === "webrtc" ? (
          <iframe
            key={`${webrtcUrl}-${retryKey}`}
            src={webrtcUrl}
            title="MediaMTX WebRTC Live Feed"
            allow="autoplay; fullscreen"
          />
        ) : (
          <>
            <video ref={videoRef} controls muted autoPlay playsInline />
            {streamError && (
              <div className="video-placeholder">
                <VideoOff size={32} color="#9ca3af" />
                <div>{streamError}</div>
                <button
                  type="button"
                  className="btn"
                  onClick={() => setRetryKey((k) => k + 1)}
                >
                  <RefreshCw size={14} /> Retry Stream
                </button>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
