import argparse
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

# Force TCP for OpenCV RTSP capture to prevent UDP packet loss / H.264 smearing.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")

import cv2
from dotenv import load_dotenv
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from backend.color import detect_color
from backend.db import EventLogger

# COCO classes for vehicles
VEHICLE_TYPES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}
OUTPUT_FPS = 15


def find_ffmpeg():
    local_ffmpeg = ROOT / "ffmpeg" / "bin" / "ffmpeg.exe"
    if local_ffmpeg.exists():
        return str(local_ffmpeg)
    return shutil.which("ffmpeg")


def start_rtsp_output(width, height, fps, url):
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        print("[warn] ffmpeg not found, skipping annotated RTSP output.")
        return None

    safe_fps = max(1, min(int(round(fps or OUTPUT_FPS)), 60))
    cmd = [
        ffmpeg, "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "bgr24",
        "-s", f"{width}x{height}",
        "-r", str(safe_fps),
        "-i", "-",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-tune", "zerolatency",
        "-g", str(safe_fps),
        "-keyint_min", str(safe_fps),
        "-bf", "0",
        "-pix_fmt", "yuv420p",
        "-f", "rtsp",
        "-rtsp_transport", "tcp",
        url,
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class ApiEventLogger:
    """Sends vehicle crossing events to the FastAPI in-memory endpoint in the background."""

    def __init__(self, api_url="http://127.0.0.1:8000/api/events"):
        self.api_url = api_url
        self.q = queue.Queue(maxsize=500)
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def log(self, vehicle_id, vehicle_type, color, direction):
        try:
            self.q.put_nowait({
                "vehicle_id": int(vehicle_id),
                "vehicle_type": vehicle_type,
                "color": color,
                "direction": direction,
            })
        except queue.Full:
            pass

    def _run(self):
        while self.running or not self.q.empty():
            try:
                item = self.q.get(timeout=0.5)
            except queue.Empty:
                continue
            if item is None:
                self.q.task_done()
                break
            try:
                data = json.dumps(item).encode("utf-8")
                req = urllib.request.Request(
                    self.api_url,
                    data=data,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=2):
                    pass
            except Exception as err:
                print(f"[api] event post failed: {err}")
            finally:
                self.q.task_done()

    def close(self):
        self.running = False
        try:
            self.q.put_nowait(None)
        except queue.Full:
            pass
        self.thread.join(timeout=3)


class LatestFrameReader:
    """Continuously drains an RTSP/live VideoCapture so inference always gets the latest frame."""

    def __init__(self, source):
        self.source = source
        self.cap = cv2.VideoCapture(source, cv2.CAP_FFMPEG)
        self.lock = threading.Lock()
        self.latest_frame = None
        self.running = False
        self.thread = None

    def isOpened(self):
        return self.cap.isOpened()

    def get(self, prop):
        return self.cap.get(prop)

    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def _loop(self):
        while self.running:
            ok, frame = self.cap.read()
            if not ok:
                print("Lost stream, retrying in 2s...")
                self.cap.release()
                time.sleep(2)
                self.cap = cv2.VideoCapture(self.source, cv2.CAP_FFMPEG)
                continue
            with self.lock:
                self.latest_frame = frame

    def read_latest(self):
        with self.lock:
            if self.latest_frame is None:
                return False, None
            return True, self.latest_frame.copy()

    def release(self):
        self.running = False
        if self.thread:
            self.thread.join(timeout=2)
        self.cap.release()


def draw_overlay(frame, detections, line_y, inbound_count, outbound_count):
    """Draw tracked vehicle boxes, counting line, and totals onto a frame copy."""
    out = frame.copy()
    for x1, y1, x2, y2, label in detections:
        cv2.rectangle(out, (x1, y1), (x2, y2), (0, 200, 120), 2)
        cv2.putText(out, label, (x1, max(20, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 200, 120), 2)

    cv2.line(out, (0, line_y), (out.shape[1], line_y), (0, 140, 255), 2)
    total = inbound_count + outbound_count
    cv2.putText(
        out,
        f"Total: {total} (In: {inbound_count}, Out: {outbound_count})",
        (20, 35),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.85,
        (255, 255, 255),
        2,
    )
    return out


def main():
    parser = argparse.ArgumentParser(description="Vehicle detection, tracking and counting")
    parser.add_argument("--source", default=os.getenv("RTSP_URL", "rtsp://127.0.0.1:8554/traffic"))
    parser.add_argument("--line-y", type=int, default=int(os.getenv("COUNTING_LINE_Y", "400")))
    parser.add_argument("--headless", action="store_true", help="Run without OpenCV window")
    parser.add_argument("--no-rtsp-out", action="store_true", help="Do not push annotated stream to MediaMTX")
    parser.add_argument("--no-db", action="store_true", help="Skip PostgreSQL inserts (for testing)")
    parser.add_argument("--max-frames", type=int, default=0, help="Stop after N frames (0 = continuous)")
    args = parser.parse_args()

    model_file = ROOT / "models" / "yolov8n.pt"
    if not model_file.exists():
        model_file = ROOT / "yolov8n.pt"

    print(f"Loading model: {model_file}")
    model = YOLO(str(model_file))

    is_stream = str(args.source).startswith(("rtsp://", "http://", "https://"))
    reader = LatestFrameReader(args.source) if is_stream else None
    cap = reader if is_stream else cv2.VideoCapture(args.source, cv2.CAP_FFMPEG)
    if not cap.isOpened():
        print(f"Error: could not open video source '{args.source}'")
        sys.exit(1)

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1280
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 720
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    print(f"Stream opened: {width}x{height} @ {src_fps:.1f} fps")

    if reader:
        reader.start()

    rtsp_out = None
    if not args.no_rtsp_out:
        out_url = os.getenv("ANNOTATED_RTSP_URL", "rtsp://127.0.0.1:8554/annotated")
        out_fps = OUTPUT_FPS if is_stream else src_fps
        print(f"Publishing annotated stream to {out_url} @ {out_fps:.0f} fps")
        rtsp_out = start_rtsp_output(width, height, out_fps, out_url)

    db_logger = ApiEventLogger() if args.no_db else EventLogger()

    prev_y = {}          # track_id -> previous center y
    counted_ids = set()  # track_ids already counted so we don't double-count
    track_colors = {}    # keep a steady color label per track_id
    inbound_count = 0
    outbound_count = 0
    frame_num = 0

    state_lock = threading.Lock()
    latest_detections = []
    writer_running = True

    def push_rtsp_loop():
        interval = 1.0 / OUTPUT_FPS
        while writer_running and rtsp_out and rtsp_out.stdin:
            t0 = time.monotonic()
            ok_f, raw = reader.read_latest()
            if ok_f and raw is not None:
                with state_lock:
                    dets = list(latest_detections)
                    in_c = inbound_count
                    out_c = outbound_count
                annotated = draw_overlay(raw, dets, args.line_y, in_c, out_c)
                try:
                    rtsp_out.stdin.write(annotated.tobytes())
                except BrokenPipeError:
                    break
            elapsed = time.monotonic() - t0
            if elapsed < interval:
                time.sleep(interval - elapsed)

    writer_thread = None
    if is_stream and rtsp_out:
        writer_thread = threading.Thread(target=push_rtsp_loop, daemon=True)
        writer_thread.start()

    try:
        while True:
            if reader:
                ok, frame = reader.read_latest()
                if not ok:
                    time.sleep(0.05)
                    continue
            else:
                ok, frame = cap.read()
                if not ok:
                    print("Finished reading video file.")
                    break

            frame_num += 1
            results = model.track(
                frame,
                persist=True,
                tracker="bytetrack.yaml",
                classes=list(VEHICLE_TYPES.keys()),
                conf=float(os.getenv("CONFIDENCE_THRESHOLD", "0.3")),
                imgsz=480,
                verbose=False,
            )

            frame_detections = []
            boxes = results[0].boxes
            for box in boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                x1, y1 = max(0, x1), max(0, y1)
                x2, y2 = min(frame.shape[1], x2), min(frame.shape[0], y2)
                if x2 <= x1 or y2 <= y1:
                    continue

                cls_id = int(box.cls[0].item())
                vtype = VEHICLE_TYPES.get(cls_id, "vehicle")
                tid = int(box.id.item()) if box.id is not None else None

                # Crop bounding box and detect vehicle color
                color = detect_color(frame[y1:y2, x1:x2])
                if tid is not None:
                    if color != "Unknown" or tid not in track_colors:
                        track_colors[tid] = color
                    color = track_colors.get(tid, color)

                    cy = (y1 + y2) // 2
                    if tid in prev_y and tid not in counted_ids:
                        direction = None
                        if prev_y[tid] < args.line_y <= cy:
                            direction = "inbound"
                            inbound_count += 1
                        elif prev_y[tid] > args.line_y >= cy:
                            direction = "outbound"
                            outbound_count += 1

                        if direction:
                            counted_ids.add(tid)
                            print(f"Counted #{tid} | {vtype} | {color} | {direction}")
                            if db_logger:
                                db_logger.log(tid, vtype, color, direction)

                    prev_y[tid] = cy

                label = f"#{tid} {vtype} ({color})" if tid is not None else f"{vtype} ({color})"
                frame_detections.append((x1, y1, x2, y2, label))

            with state_lock:
                latest_detections = frame_detections

            annotated = draw_overlay(frame, frame_detections, args.line_y, inbound_count, outbound_count)

            if not is_stream and rtsp_out and rtsp_out.stdin:
                try:
                    rtsp_out.stdin.write(annotated.tobytes())
                except BrokenPipeError:
                    rtsp_out = None

            if not args.headless:
                cv2.imshow("Vehicle Analytics", annotated)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break

            if args.max_frames and frame_num >= args.max_frames:
                break

    except KeyboardInterrupt:
        print("Stopped by user.")
    finally:
        writer_running = False
        if writer_thread:
            writer_thread.join(timeout=2)
        cap.release()
        if rtsp_out:
            try:
                if rtsp_out.stdin:
                    rtsp_out.stdin.close()
                rtsp_out.terminate()
            except Exception:
                pass
        if not args.headless:
            cv2.destroyAllWindows()
        if db_logger:
            db_logger.close()


if __name__ == "__main__":
    main()
