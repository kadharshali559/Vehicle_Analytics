"""
NVIDIA DeepStream 7.x Vehicle Analytics Pipeline (Python / pyds).

Implements the full PDF Phase 2 & Phase 3 architecture:
  RTSP (MediaMTX) -> uridecodebin -> nvstreammux
    -> Primary nvinfer (Vehicle Detection: TrafficCamNet / YOLO)
    -> nvtracker (NvDCF multi-object tracking)
    -> Secondary nvinfer (Vehicle Color Classifier on cropped boxes)
    -> nvdsanalytics (Line-crossing analytics)
    -> Pad Probe (extracts bbox/track/color/line-crossing -> Async PostgreSQL / ZMQ)
    -> nvdsosd -> RTSP Sink (MediaMTX annotated feed) or fakesink
"""

from __future__ import annotations

import argparse
import logging
import os
import queue
import sys
import threading
import time
from pathlib import Path
from typing import Optional

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402
import pyds  # noqa: E402
import psycopg2  # noqa: E402

try:
    import zmq
except ImportError:
    zmq = None

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("deepstream_vehicle_analytics")

BASE_DIR = Path(__file__).resolve().parent
CONFIG_DIR = BASE_DIR / "configs"


class AsyncPostgresLogger:
    """Asynchronous background worker inserting DeepStream crossing events into PostgreSQL."""

    INSERT_SQL = """
        INSERT INTO vehicle_events (
            vehicle_id, vehicle_type, vehicle_color, direction, confidence
        )
        VALUES (%s, %s, %s, %s, %s)
    """

    def __init__(self, zmq_endpoint: Optional[str] = None) -> None:
        self._queue: queue.Queue[Optional[tuple]] = queue.Queue(maxsize=2048)
        self._stop = threading.Event()
        self._conn = None
        self._zmq_socket = None
        if zmq_endpoint and zmq is not None:
            ctx = zmq.Context.instance()
            self._zmq_socket = ctx.socket(zmq.PUB)
            self._zmq_socket.bind(zmq_endpoint)
            logger.info("ZeroMQ publisher bound on %s", zmq_endpoint)

        self._thread = threading.Thread(
            target=self._run, name="DeepStreamAsyncDB", daemon=True
        )
        self._thread.start()

    def enqueue(
        self,
        vehicle_id: int,
        vehicle_type: str,
        vehicle_color: str,
        direction: str,
        confidence: float,
    ) -> None:
        payload = (
            int(vehicle_id),
            str(vehicle_type),
            str(vehicle_color),
            str(direction),
            float(confidence),
        )
        try:
            self._queue.put_nowait(payload)
        except queue.Full:
            logger.warning("DB queue full; dropping event %s", payload)

    def _connect(self):
        if self._conn is not None and self._conn.closed == 0:
            return self._conn
        self._conn = psycopg2.connect(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", "5432")),
            database=os.getenv("DB_NAME", "vehicle_analytics"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD", "root"),
        )
        return self._conn

    def _run(self) -> None:
        while not self._stop.is_set() or not self._queue.empty():
            try:
                item = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue

            if item is None:
                self._queue.task_done()
                break

            if self._zmq_socket is not None:
                try:
                    self._zmq_socket.send_json(
                        {
                            "vehicle_id": item[0],
                            "vehicle_type": item[1],
                            "vehicle_color": item[2],
                            "direction": item[3],
                            "confidence": item[4],
                        }
                    )
                except Exception as exc:
                    logger.warning("ZeroMQ publish error: %s", exc)

            try:
                conn = self._connect()
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(self.INSERT_SQL, item)
            except Exception as exc:
                logger.error("PostgreSQL insert failed: %s", exc)
                if self._conn is not None:
                    try:
                        self._conn.close()
                    except Exception:
                        pass
                    self._conn = None
                time.sleep(1.0)
            finally:
                self._queue.task_done()

    def close(self) -> None:
        self._stop.set()
        self._queue.put(None)
        self._thread.join(timeout=5.0)
        if self._conn is not None:
            self._conn.close()


class DeepStreamVehiclePipeline:
    """Builds and runs the GStreamer + DeepStream inference and analytics pipeline."""

    def __init__(self, rtsp_uri: str, output_rtsp_uri: Optional[str] = None) -> None:
        self.rtsp_uri = rtsp_uri
        self.output_rtsp_uri = output_rtsp_uri
        self.db_logger = AsyncPostgresLogger(os.getenv("ZMQ_PUB_ENDPOINT"))
        self.counted_ids: set[int] = set()
        self.loop: Optional[GLib.MainLoop] = None

    @staticmethod
    def _extract_color_label(obj_meta) -> str:
        """Read secondary classifier (SGIE) result from NvDsClassifierMeta."""
        l_classifier = obj_meta.classifier_meta_list
        while l_classifier is not None:
            try:
                cmeta = pyds.NvDsClassifierMeta.cast(l_classifier.data)
            except StopIteration:
                break
            l_label = cmeta.label_info_list
            while l_label is not None:
                try:
                    linfo = pyds.NvDsLabelInfo.cast(l_label.data)
                    if linfo.result_label:
                        return str(linfo.result_label)
                except StopIteration:
                    break
                l_label = l_label.next
            l_classifier = l_classifier.next
        return "Unknown"

    def analytics_src_pad_buffer_probe(self, pad, info, u_data):
        """
        Pad probe attached after nvdsanalytics.
        Extracts tracked vehicle IDs, primary class, secondary color label,
        and line-crossing status, then logs crossings asynchronously.
        """
        gst_buffer = info.get_buffer()
        if not gst_buffer:
            return Gst.PadProbeReturn.OK

        batch_meta = pyds.gst_buffer_get_nvds_batch_meta(hash(gst_buffer))
        l_frame = batch_meta.frame_meta_list

        while l_frame is not None:
            try:
                frame_meta = pyds.NvDsFrameMeta.cast(l_frame.data)
            except StopIteration:
                break

            l_obj = frame_meta.obj_meta_list
            while l_obj is not None:
                try:
                    obj_meta = pyds.NvDsObjectMeta.cast(l_obj.data)
                except StopIteration:
                    break

                track_id = int(obj_meta.object_id)
                vehicle_type = obj_meta.obj_label or "vehicle"
                confidence = float(obj_meta.confidence)
                vehicle_color = self._extract_color_label(obj_meta)

                # Inspect nvdsanalytics user metadata attached to this object
                l_user = obj_meta.obj_user_meta_list
                while l_user is not None:
                    try:
                        user_meta = pyds.NvDsUserMeta.cast(l_user.data)
                    except StopIteration:
                        break

                    if (
                        user_meta.base_meta.meta_type
                        == pyds.NvDsMetaType.NVDS_OBJ_META_ANALYTICS
                    ):
                        analytics_meta = pyds.NvDsAnalyticsObjInfo.cast(
                            user_meta.user_meta_data
                        )
                        if analytics_meta.lcStatus and track_id not in self.counted_ids:
                            self.counted_ids.add(track_id)
                            direction = str(analytics_meta.lcStatus[0])
                            logger.info(
                                "DS CROSSING | ID=%d | Type=%s | Color=%s | Dir=%s",
                                track_id,
                                vehicle_type,
                                vehicle_color,
                                direction,
                            )
                            self.db_logger.enqueue(
                                vehicle_id=track_id,
                                vehicle_type=vehicle_type,
                                vehicle_color=vehicle_color,
                                direction=direction,
                                confidence=confidence,
                            )
                    l_user = l_user.next

                l_obj = l_obj.next

            try:
                l_frame = l_frame.next
            except StopIteration:
                break

        return Gst.PadProbeReturn.OK

    @staticmethod
    def _cb_newpad(decodebin, decoder_src_pad, data):
        caps = decoder_src_pad.get_current_caps()
        gststruct = caps.get_structure(0)
        gstname = gststruct.get_name()
        source_bin = data
        features = caps.get_features(0)

        if "video" in gstname and features.contains("memory:NVMM"):
            bin_ghost_pad = source_bin.get_static_pad("src")
            if not bin_ghost_pad.set_target(decoder_src_pad):
                logger.error("Failed to link decoder src pad to source bin ghost pad")

    def _create_source_bin(self, index: int, uri: str) -> Gst.Bin:
        bin_name = f"source-bin-{index:02d}"
        nbin = Gst.Bin.new(bin_name)
        uri_decode_bin = Gst.ElementFactory.make("uridecodebin", "uri-decode-bin")
        uri_decode_bin.set_property("uri", uri)
        uri_decode_bin.connect("pad-added", self._cb_newpad, nbin)
        Gst.Bin.add(nbin, uri_decode_bin)
        nbin.add_pad(Gst.GhostPad.new_no_target("src", Gst.PadDirection.SRC))
        return nbin

    def _bus_call(self, bus, message, loop):
        t = message.type
        if t == Gst.MessageType.EOS:
            logger.info("End-of-stream received.")
            loop.quit()
        elif t == Gst.MessageType.ERROR:
            err, debug = message.parse_error()
            logger.error("GStreamer error: %s (%s)", err, debug)
            loop.quit()
        return True

    def run(self) -> None:
        Gst.init(None)
        pipeline = Gst.Pipeline.new("vehicle-analytics-pipeline")

        streammux = Gst.ElementFactory.make("nvstreammux", "stream-muxer")
        streammux.set_property("width", 1280)
        streammux.set_property("height", 720)
        streammux.set_property("batch-size", 1)
        streammux.set_property("batched-push-timeout", 40000)
        streammux.set_property("live-source", 1)

        source_bin = self._create_source_bin(0, self.rtsp_uri)

        pgie = Gst.ElementFactory.make("nvinfer", "primary-inference")
        pgie.set_property(
            "config-file-path", str(CONFIG_DIR / "pgie_trafficcamnet_config.txt")
        )

        tracker = Gst.ElementFactory.make("nvtracker", "tracker")
        tracker.set_property("tracker-width", 640)
        tracker.set_property("tracker-height", 384)
        tracker.set_property(
            "ll-lib-file", "/opt/nvidia/deepstream/deepstream/lib/libnvds_nvmultiobjecttracker.so"
        )
        tracker.set_property(
            "ll-config-file", str(CONFIG_DIR / "tracker_config_nvdcf.yml")
        )

        sgie = Gst.ElementFactory.make("nvinfer", "secondary-color-classifier")
        sgie.set_property(
            "config-file-path", str(CONFIG_DIR / "sgie_vehicle_color_config.txt")
        )

        nvanalytics = Gst.ElementFactory.make("nvdsanalytics", "analytics")
        nvanalytics.set_property(
            "config-file", str(CONFIG_DIR / "nvdsanalytics_config.txt")
        )

        nvvidconv = Gst.ElementFactory.make("nvvideoconvert", "convertor")
        nvosd = Gst.ElementFactory.make("nvdsosd", "onscreendisplay")

        if self.output_rtsp_uri:
            nvvidconv_out = Gst.ElementFactory.make("nvvideoconvert", "convertor-out")
            encoder = Gst.ElementFactory.make("nvv4l2h264enc", "h264-enc")
            encoder.set_property("bitrate", 4000000)
            parser = Gst.ElementFactory.make("h264parse", "h264-parse")
            sink = Gst.ElementFactory.make("rtspclientsink", "rtsp-sink")
            sink.set_property("location", self.output_rtsp_uri)
            sink.set_property("protocols", "tcp")
            elements = [
                streammux,
                source_bin,
                pgie,
                tracker,
                sgie,
                nvanalytics,
                nvvidconv,
                nvosd,
                nvvidconv_out,
                encoder,
                parser,
                sink,
            ]
        else:
            sink = Gst.ElementFactory.make("fakesink", "fake-sink")
            elements = [
                streammux,
                source_bin,
                pgie,
                tracker,
                sgie,
                nvanalytics,
                nvvidconv,
                nvosd,
                sink,
            ]

        for elem in elements:
            if elem is None:
                raise RuntimeError("Failed to create one or more GStreamer/DeepStream elements.")
            pipeline.add(elem)

        sinkpad = streammux.get_request_pad("sink_0")
        srcpad = source_bin.get_static_pad("src")
        srcpad.link(sinkpad)

        streammux.link(pgie)
        pgie.link(tracker)
        tracker.link(sgie)
        sgie.link(nvanalytics)
        nvanalytics.link(nvvidconv)
        nvvidconv.link(nvosd)

        if self.output_rtsp_uri:
            nvosd.link(nvvidconv_out)
            nvvidconv_out.link(encoder)
            encoder.link(parser)
            parser.link(sink)
        else:
            nvosd.link(sink)

        analytics_src_pad = nvanalytics.get_static_pad("src")
        analytics_src_pad.add_probe(
            Gst.PadProbeType.BUFFER, self.analytics_src_pad_buffer_probe, 0
        )

        self.loop = GLib.MainLoop()
        bus = pipeline.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self._bus_call, self.loop)

        logger.info("Starting DeepStream pipeline on %s", self.rtsp_uri)
        pipeline.set_state(Gst.State.PLAYING)
        try:
            self.loop.run()
        except KeyboardInterrupt:
            logger.info("DeepStream pipeline stopped by user.")
        finally:
            pipeline.set_state(Gst.State.NULL)
            self.db_logger.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="DeepStream Vehicle Analytics")
    parser.add_argument(
        "--rtsp-uri",
        default=os.getenv("RTSP_URL", "rtsp://127.0.0.1:8554/traffic"),
        help="Input MediaMTX RTSP stream URI",
    )
    parser.add_argument(
        "--output-rtsp-uri",
        default=os.getenv("ANNOTATED_RTSP_URL", ""),
        help="Optional MediaMTX RTSP URI to publish annotated stream",
    )
    args = parser.parse_args()

    app = DeepStreamVehiclePipeline(
        rtsp_uri=args.rtsp_uri,
        output_rtsp_uri=args.output_rtsp_uri or None,
    )
    app.run()


if __name__ == "__main__":
    main()
