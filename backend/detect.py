"""
Local Python/CPU Vision Pipeline (Windows/CPU fallback for NVIDIA DeepStream).

Connects to MediaMTX RTSP stream, runs YOLOv8 primary detection + ByteTrack
multi-object tracking, runs secondary HSV color classification on cropped
bounding boxes, evaluates virtual line crossing, inserts events asynchronously
into PostgreSQL, and optionally publishes the annotated feed back to MediaMTX
for live HLS/WebRTC viewing on the React dashboard.
"""

from __future__ import annotations

import argparse
import logging
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

import cv2
from ultralytics import YOLO

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.color_classifier import classify_vehicle_color  # noqa: E402
from backend.database import AsyncEventWriter  # noqa: E402
from backend.tracker import VehicleTracker  # noqa: E402
from backend.vehicle_counter import VehicleCounter  # noqa: E402
from config.settings import settings  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("vehicle_pipeline")

# COCO class IDs for vehicles
VEHICLE_CLASS_NAMES: dict[int, str] = {
    2: "car",
    3: "motorcycle",
    5: "bus",
    7: "truck",
}
VEHICLE_CLASSES = list(VEHICLE_CLASS_NAMES.keys())


def resolve_ffmpeg_executable() -> Optional[str]:
    """Locate local bundled ffmpeg.exe or system ffmpeg on PATH."""
    bundled = BASE_DIR / "ffmpeg" / "bin" / "ffmpeg.exe"
    if bundled.exists():
        return str(bundled)
    return shutil.which("ffmpeg")


def start_rtsp_publisher(
    width: int, height: int, fps: float, output_url: str
) -> Optional[subprocess.Popen]:
    """Start an FFmpeg child process that publishes raw BGR frames to MediaMTX."""
    ffmpeg_bin = resolve_ffmpeg_executable()
    if not ffmpeg_bin:
        logger.warning("FFmpeg not found; annotated RTSP publishing disabled.")
        return None

    safe_fps = max(1, min(int(round(fps)) if fps > 0 else 25, 60))
    cmd = [
        ffmpeg_bin,
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{width}x{height}",
        "-r",
        str(safe_fps),
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-tune",
        "zerolatency",
        "-pix_fmt",
        "yuv420p",
        "-f",
        "rtsp",
        "-rtsp_transport",
        "tcp",
        output_url,
    ]
    try:
        logger.info("Starting annotated RTSP stream publisher -> %s", output_url)
        return subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception as exc:
        logger.warning("Could not launch FFmpeg RTSP publisher: %s", exc)
        return None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Real-Time Vehicle Analytics Pipeline (YOLOv8 + ByteTrack)"
    )
    parser.add_argument(
        "--source",
        default=settings.RTSP_URL,
        help="Input RTSP URL or video file path",
    )
    parser.add_argument(
        "--line-y",
        type=int,
        default=settings.COUNTING_LINE_Y,
        help="Y-coordinate of virtual counting line",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        default=settings.HEADLESS,
        help="Disable OpenCV GUI window",
    )
    parser.add_argument(
        "--no-rtsp-out",
        action="store_true",
        default=not settings.PUSH_ANNOTATED_RTSP,
        help="Disable pushing annotated stream back to MediaMTX",
    )
    parser.add_argument(
        "--no-db",
        action="store_true",
        default=False,
        help="Disable PostgreSQL insertion (dry-run / offline smoke test)",
    )
    parser.add_argument(
        "--max-frames",
        type=int,
        default=0,
        help="Stop after processing N frames (0 = run continuously)",
    )
    return parser.parse_args()


def run_pipeline(args: argparse.Namespace) -> None:
    model_path = Path(settings.MODEL_PATH)
    if not model_path.exists():
        fallback = BASE_DIR / "yolov8n.pt"
        model_path = fallback if fallback.exists() else model_path

    logger.info("Loading primary detector model: %s", model_path)
    model = YOLO(str(model_path))

    tracker = VehicleTracker()
    counter = VehicleCounter(args.line_y)
    db_writer: Optional[AsyncEventWriter] = None if args.no_db else AsyncEventWriter()

    logger.info("Connecting to video source: %s", args.source)
    cap = cv2.VideoCapture(args.source, cv2.CAP_FFMPEG)
    if not cap.isOpened():
        logger.error(
            "Cannot connect to video source '%s'. Check MediaMTX and FFmpeg.",
            args.source,
        )
        if db_writer is not None:
            db_writer.close()
        sys.exit(1)

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1280
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 720
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    logger.info("Stream connected (%dx%d @ %.1f FPS)", width, height, fps)

    rtsp_proc: Optional[subprocess.Popen] = None
    if not args.no_rtsp_out:
        rtsp_proc = start_rtsp_publisher(
            width, height, fps, settings.ANNOTATED_RTSP_URL
        )

    # Cache last known color per track_id to stabilize display labels
    track_colors: dict[int, str] = {}
    is_live_stream = str(args.source).lower().startswith(
        ("rtsp://", "rtsps://", "http://", "https://", "rtmp://")
    )
    frame_count = 0

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                if not is_live_stream:
                    logger.info("Reached end of video file '%s'.", args.source)
                    break
                logger.warning("Frame read failed; attempting stream reconnect...")
                cap.release()
                time.sleep(2.0)
                cap = cv2.VideoCapture(args.source, cv2.CAP_FFMPEG)
                if not cap.isOpened():
                    logger.error("Reconnect failed. Exiting pipeline.")
                    break
                continue

            frame_count += 1

            results = model.track(
                frame,
                persist=True,
                tracker="bytetrack.yaml",
                classes=VEHICLE_CLASSES,
                conf=settings.CONFIDENCE_THRESHOLD,
                imgsz=640,
                verbose=False,
            )
            result = results[0]

            track_ids = (
                result.boxes.id.int().cpu().tolist()
                if result.boxes.id is not None
                else None
            )
            current_ids = tracker.update(track_ids)

            annotated_frame = frame.copy()

            for box in result.boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0].cpu().numpy())
                x1 = max(0, x1)
                y1 = max(0, y1)
                x2 = min(frame.shape[1], x2)
                y2 = min(frame.shape[0], y2)
                if x2 <= x1 or y2 <= y1:
                    continue

                cls_id = int(box.cls[0].item()) if box.cls is not None else 2
                vehicle_type = VEHICLE_CLASS_NAMES.get(cls_id, "vehicle")
                conf = float(box.conf[0].item()) if box.conf is not None else 0.0
                vehicle_id = int(box.id.item()) if box.id is not None else None

                crop = frame[y1:y2, x1:x2]
                color = classify_vehicle_color(crop)
                if vehicle_id is not None:
                    if color != "Unknown" or vehicle_id not in track_colors:
                        track_colors[vehicle_id] = color
                    color = track_colors.get(vehicle_id, color)

                # Line crossing detection + async PostgreSQL logging
                if vehicle_id is not None:
                    center_x = (x1 + x2) // 2
                    center_y = (y1 + y2) // 2
                    crossing = counter.update(vehicle_id, center_x, center_y)
                    if crossing is not None:
                        logger.info(
                            "CROSSING | ID=%d | Type=%s | Color=%s | Dir=%s | Conf=%.2f",
                            crossing.vehicle_id,
                            vehicle_type,
                            color,
                            crossing.direction,
                            conf,
                        )
                        if db_writer is not None:
                            db_writer.enqueue(
                                vehicle_id=crossing.vehicle_id,
                                vehicle_type=vehicle_type,
                                vehicle_color=color,
                                direction=crossing.direction,
                                confidence=conf,
                            )

                # Draw bounding box and label
                label = (
                    f"#{vehicle_id} {vehicle_type} ({color})"
                    if vehicle_id is not None
                    else f"{vehicle_type} ({color})"
                )
                cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), (16, 185, 129), 2)
                cv2.putText(
                    annotated_frame,
                    label,
                    (x1, max(20, y1 - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (16, 185, 129),
                    2,
                )

            # Draw virtual counting line & HUD overlay
            cv2.line(
                annotated_frame,
                (0, args.line_y),
                (frame.shape[1], args.line_y),
                (0, 140, 255),
                2,
            )
            cv2.putText(
                annotated_frame,
                f"Active: {len(current_ids)} | Crossed: {counter.get_count()} "
                f"(In: {counter.inbound_count}, Out: {counter.outbound_count})",
                (20, 36),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (255, 255, 255),
                2,
            )

            # Push annotated frame to MediaMTX if FFmpeg pipe is alive
            if rtsp_proc is not None and rtsp_proc.stdin is not None:
                try:
                    rtsp_proc.stdin.write(annotated_frame.tobytes())
                except BrokenPipeError:
                    logger.warning("Annotated RTSP FFmpeg pipe closed.")
                    rtsp_proc = None

            if not args.headless:
                cv2.imshow("Vehicle Analytics - Real-Time Pipeline", annotated_frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break

            if args.max_frames > 0 and frame_count >= args.max_frames:
                logger.info("Reached max frames limit (%d). Stopping.", args.max_frames)
                break

    except KeyboardInterrupt:
        logger.info("Pipeline interrupted by user.")
    finally:
        cap.release()
        if rtsp_proc is not None:
            try:
                if rtsp_proc.stdin:
                    rtsp_proc.stdin.close()
                rtsp_proc.terminate()
            except Exception:
                pass
        if not args.headless:
            cv2.destroyAllWindows()
        if db_writer is not None:
            db_writer.close()
        logger.info("Vehicle analytics pipeline stopped cleanly.")


if __name__ == "__main__":
    run_pipeline(parse_args())
