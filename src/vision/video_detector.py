"""OpenCV + YOLOv8 vehicle detection & ByteTrack wrapper (intended for Colab GPU).

NOTE: Model weights and inference are lazy-loaded only when `load_model()` or
`process_video()` is explicitly invoked, so importing this module locally does
not trigger PyTorch/YOLO execution.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import time
from typing import Any

import cv2

from .schema import (
    COCO_TO_VEHICLE_TYPE,
    DEFAULT_INTERSECTION_CENTER_1080P,
    DEFAULT_INTERSECTION_LINES_1080P,
    scale_lines_for_resolution,
)
from .vehicle_counter import LineCrossingVehicleCounter, TrackedDetection


@dataclass
class DetectorConfig:
    """Inference hyperparameters for YOLOv8 + ByteTrack."""

    model_name: str = "yolov8n.pt"
    conf: float = 0.25
    iou: float = 0.45
    imgsz: int = 640
    tracker: str = "bytetrack.yaml"
    device: str | int | None = None  # None -> auto GPU on Colab, or "0" / "cpu"


class VehicleDetector:
    """Detect and track 4 motor vehicle classes (car, motorcycle, bus, truck)."""

    def __init__(self, config: DetectorConfig | None = None) -> None:
        self.config = config or DetectorConfig()
        self._model: Any = None

    def load_model(self) -> Any:
        """Lazy-load Ultralytics YOLO model (run on Google Colab GPU)."""
        if self._model is None:
            from ultralytics import YOLO  # lazy import to avoid local load

            self._model = YOLO(self.config.model_name)
        return self._model

    @staticmethod
    def read_video_metadata(video_path: str | Path) -> dict[str, Any]:
        """Read video resolution, FPS, frame count, and duration via OpenCV only."""
        path = Path(video_path)
        cap = cv2.VideoCapture(str(path))
        if not cap.isOpened():
            raise FileNotFoundError(f"Cannot open video file: {path}")
        try:
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            duration_s = frame_count / fps if fps > 0 else 0.0
            return {
                "filename": path.name,
                "width": width,
                "height": height,
                "fps": round(fps, 3),
                "frame_count": frame_count,
                "duration_s": round(duration_s, 3),
            }
        finally:
            cap.release()

    def process_video(
        self,
        video_path: str | Path,
        output_csv_path: str | Path,
        bin_size_s: float = 10.0,
        lines: dict[str, tuple[tuple[int, int], tuple[int, int]]] | None = None,
        intersection_center: tuple[float, float] | None = None,
        output_annotated_video: str | Path | None = None,
        max_frames: int | None = None,
    ) -> dict[str, Any]:
        """Run YOLOv8 + ByteTrack on a video (designed for Google Colab GPU)."""
        model = self.load_model()
        meta = self.read_video_metadata(video_path)
        width, height, fps = meta["width"], meta["height"], meta["fps"]

        if lines is None or intersection_center is None:
            scaled_lines, scaled_center = scale_lines_for_resolution(
                DEFAULT_INTERSECTION_LINES_1080P,
                DEFAULT_INTERSECTION_CENTER_1080P,
                target_width=width,
                target_height=height,
            )
            lines = lines or scaled_lines
            intersection_center = intersection_center or scaled_center

        counter = LineCrossingVehicleCounter(
            lines=lines,
            intersection_center=intersection_center,
        )

        cap = cv2.VideoCapture(str(video_path))
        writer = None
        if output_annotated_video is not None:
            out_vid = Path(output_annotated_video)
            out_vid.parent.mkdir(parents=True, exist_ok=True)
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            writer = cv2.VideoWriter(str(out_vid), fourcc, fps or 24.0, (width, height))

        target_classes = sorted(COCO_TO_VEHICLE_TYPE.keys())
        frame_idx = 0
        t0 = time.perf_counter()

        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                if max_frames is not None and frame_idx >= max_frames:
                    break

                results = model.track(
                    frame,
                    persist=True,
                    classes=target_classes,
                    conf=self.config.conf,
                    iou=self.config.iou,
                    imgsz=self.config.imgsz,
                    tracker=self.config.tracker,
                    device=self.config.device,
                    verbose=False,
                )

                detections: list[TrackedDetection] = []
                res = results[0]
                if res.boxes is not None and res.boxes.id is not None:
                    boxes_xyxy = res.boxes.xyxy.cpu().tolist()
                    cls_ids = res.boxes.cls.int().cpu().tolist()
                    track_ids = res.boxes.id.int().cpu().tolist()
                    confs = res.boxes.conf.cpu().tolist()

                    for xyxy, cls_id, tid, conf in zip(
                        boxes_xyxy, cls_ids, track_ids, confs
                    ):
                        vtype = COCO_TO_VEHICLE_TYPE.get(cls_id)
                        if vtype is None:
                            continue
                        detections.append(
                            TrackedDetection(
                                track_id=tid,
                                vehicle_type=vtype,
                                bbox_xyxy=tuple(xyxy),
                                confidence=float(conf),
                            )
                        )

                timestamp_s = frame_idx / fps if fps > 0 else float(frame_idx)
                counter.update(timestamp_s=timestamp_s, detections=detections)

                if writer is not None:
                    annotated = res.plot()
                    for direction, (p1, p2) in lines.items():
                        cv2.line(annotated, p1, p2, (0, 255, 255), 3)
                        mid = ((p1[0] + p2[0]) // 2, (p1[1] + p2[1]) // 2 - 10)
                        cnt = counter.summary_by_direction().get(direction, 0)
                        cv2.putText(
                            annotated,
                            f"{direction}: {cnt}",
                            mid,
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.9,
                            (0, 255, 255),
                            2,
                        )
                    writer.write(annotated)

                frame_idx += 1
        finally:
            cap.release()
            if writer is not None:
                writer.release()

        elapsed_s = time.perf_counter() - t0
        processed_duration_s = (
            frame_idx / fps if fps > 0 else float(max(frame_idx, 1))
        )
        inference_fps = frame_idx / elapsed_s if elapsed_s > 0 else 0.0

        run_meta = {
            **meta,
            "model_name": self.config.model_name,
            "conf": self.config.conf,
            "iou": self.config.iou,
            "imgsz": self.config.imgsz,
            "tracker": self.config.tracker,
            "processed_frames": frame_idx,
            "processing_time_s": round(elapsed_s, 2),
            "inference_fps": round(inference_fps, 2),
        }
        df = counter.export_csv(
            output_csv_path=output_csv_path,
            duration_s=processed_duration_s,
            bin_size_s=bin_size_s,
            source_video=meta["filename"],
            metadata=run_meta,
        )
        return {"metadata": run_meta, "dataframe": df, "counts": counter.summary_by_direction()}
