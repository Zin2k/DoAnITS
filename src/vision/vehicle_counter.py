"""Line-crossing vehicle counter producing standardized traffic_counts.csv (W1-05/W2-05)."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Mapping

import pandas as pd

from .schema import (
    DEFAULT_INTERSECTION_CENTER_1080P,
    DEFAULT_INTERSECTION_LINES_1080P,
    CrossingEvent,
    build_dense_traffic_counts,
    crossed_line_inward,
)


@dataclass(frozen=True)
class TrackedDetection:
    """Single tracked vehicle bounding box at one video frame."""

    track_id: int
    vehicle_type: str
    bbox_xyxy: tuple[float, float, float, float]
    confidence: float = 1.0

    @property
    def bottom_center(self) -> tuple[float, float]:
        x1, _y1, x2, y2 = self.bbox_xyxy
        return ((x1 + x2) * 0.5, y2)


class LineCrossingVehicleCounter:
    """Count vehicles entering each approach (N/S/E/W) without double-counting."""

    def __init__(
        self,
        lines: Mapping[str, tuple[tuple[int, int], tuple[int, int]]] | None = None,
        intersection_center: tuple[float, float] = DEFAULT_INTERSECTION_CENTER_1080P,
    ) -> None:
        self.lines: dict[str, tuple[tuple[int, int], tuple[int, int]]] = dict(
            lines if lines is not None else DEFAULT_INTERSECTION_LINES_1080P
        )
        self.intersection_center = intersection_center
        self._last_positions: dict[int, tuple[float, float]] = {}
        self._counted_keys: set[tuple[int, str]] = set()
        self.events: list[CrossingEvent] = []

    def reset(self) -> None:
        """Clear all tracking state and recorded events."""
        self._last_positions.clear()
        self._counted_keys.clear()
        self.events.clear()

    def update(
        self,
        timestamp_s: float,
        detections: list[TrackedDetection],
    ) -> list[CrossingEvent]:
        """Update tracks with current frame detections and return new crossing events."""
        new_events: list[CrossingEvent] = []
        for det in detections:
            curr_pt = det.bottom_center
            prev_pt = self._last_positions.get(det.track_id)
            self._last_positions[det.track_id] = curr_pt

            if prev_pt is None:
                continue

            for direction, (line_start, line_end) in self.lines.items():
                key = (det.track_id, direction)
                if key in self._counted_keys:
                    continue
                if crossed_line_inward(
                    prev_pt=prev_pt,
                    curr_pt=curr_pt,
                    line_start=line_start,
                    line_end=line_end,
                    intersection_center=self.intersection_center,
                ):
                    self._counted_keys.add(key)
                    ev = CrossingEvent(
                        timestamp_s=timestamp_s,
                        track_id=det.track_id,
                        direction=direction,
                        vehicle_type=det.vehicle_type,
                        confidence=det.confidence,
                    )
                    self.events.append(ev)
                    new_events.append(ev)

        return new_events

    def summary_by_direction(self) -> dict[str, int]:
        """Return total counted vehicles per approach direction."""
        totals = {d: 0 for d in sorted(self.lines)}
        for ev in self.events:
            totals[ev.direction] = totals.get(ev.direction, 0) + 1
        return totals

    def to_dataframe(
        self,
        duration_s: float,
        bin_size_s: float,
        source_video: str,
    ) -> pd.DataFrame:
        """Export recorded events as a validated dense-grid traffic_counts DataFrame."""
        return build_dense_traffic_counts(
            events=self.events,
            duration_s=duration_s,
            bin_size_s=bin_size_s,
            source_video=source_video,
        )

    def export_csv(
        self,
        output_csv_path: str | Path,
        duration_s: float,
        bin_size_s: float,
        source_video: str,
        metadata: dict[str, object] | None = None,
    ) -> pd.DataFrame:
        """Write traffic_counts.csv and optional traffic_counts_meta.json."""
        out_path = Path(output_csv_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        df = self.to_dataframe(
            duration_s=duration_s,
            bin_size_s=bin_size_s,
            source_video=source_video,
        )
        df.to_csv(out_path, index=False, encoding="utf-8")

        if metadata is not None:
            meta_path = out_path.with_name(f"{out_path.stem}_meta.json")
            meta_payload = {
                **metadata,
                "source_video": source_video,
                "duration_s": duration_s,
                "bin_size_s": bin_size_s,
                "total_counted_vehicles": len(self.events),
                "counts_by_direction": self.summary_by_direction(),
                "lines": {k: [list(v[0]), list(v[1])] for k, v in self.lines.items()},
                "intersection_center": list(self.intersection_center),
            }
            meta_path.write_text(
                json.dumps(meta_payload, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        return df
