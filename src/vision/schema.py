"""Data schemas, COCO-to-SUMO mappings, and pure-geometry helpers for W1-05/W2-05.

Reference specification: docs/architecture/vision_and_kpi_schema.md
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable, Mapping, Sequence

import pandas as pd

# Canonical enums shared across Vision -> Traffic Flow (SUMO) -> Benchmark
DIRECTIONS: tuple[str, ...] = ("E", "N", "S", "W")
VEHICLE_TYPES: tuple[str, ...] = ("bus", "car", "motorcycle", "truck")

# Pretrained YOLOv8 (COCO) class IDs -> standardized ITS / SUMO vType names
COCO_TO_VEHICLE_TYPE: dict[int, str] = {
    2: "car",
    3: "motorcycle",
    5: "bus",
    7: "truck",
}

# Column contracts (see docs/architecture/vision_and_kpi_schema.md)
TRAFFIC_COUNTS_COLUMNS: list[str] = [
    "time_bin_start_s",
    "time_bin_end_s",
    "direction",
    "vehicle_type",
    "count",
    "flow_veh_per_hour",
    "source_video",
]

BENCHMARK_SUMMARY_COLUMNS: list[str] = [
    "run_id",
    "scenario",
    "controller_type",
    "strategy",
    "seed",
    "sim_duration_s",
    "step_length_s",
    "avg_waiting_time_s",
    "avg_queue_length_veh",
    "avg_travel_time_s",
    "throughput_veh_per_h",
    "total_arrived_vehicles",
    "phase_switches",
    "avg_green_duration_s",
    "starvation_guard_triggers",
    "objective_score",
    "step_metrics_path",
]

STEP_METRICS_COLUMNS: list[str] = [
    "sim_time_s",
    "current_phase",
    "phase_changed",
    "action_reason",
    "total_queue_length",
    "queue_N",
    "queue_S",
    "queue_E",
    "queue_W",
    "mean_waiting_time_s",
    "mean_speed_mps",
    "vehicles_in_network",
    "cumulative_arrived",
]

# Calibrated incoming stop-line segments for data/raw/sample_intersection.mp4 (1920x1080)
# Each line spans the incoming lanes of one approach; inward crossing is determined
# relative to DEFAULT_INTERSECTION_CENTER_1080P.
DEFAULT_INTERSECTION_CENTER_1080P: tuple[float, float] = (1000.0, 680.0)
DEFAULT_INTERSECTION_LINES_1080P: dict[str, tuple[tuple[int, int], tuple[int, int]]] = {
    "N": ((450, 565), (850, 530)),
    "S": ((1150, 875), (1690, 770)),
    "W": ((410, 690), (490, 890)),
    "E": ((1300, 515), (1530, 665)),
}


@dataclass(frozen=True)
class CrossingEvent:
    """Single vehicle crossing event detected at an intersection approach line."""

    timestamp_s: float
    track_id: int
    direction: str
    vehicle_type: str
    confidence: float = 1.0


def _cross2d(
    o: tuple[float, float], a: tuple[float, float], b: tuple[float, float]
) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _segments_intersect(
    p1: tuple[float, float],
    p2: tuple[float, float],
    q1: tuple[float, float],
    q2: tuple[float, float],
) -> bool:
    """Return True if line segment p1-p2 intersects segment q1-q2."""
    d1 = _cross2d(q1, q2, p1)
    d2 = _cross2d(q1, q2, p2)
    d3 = _cross2d(p1, p2, q1)
    d4 = _cross2d(p1, p2, q2)

    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and (
        (d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)
    ):
        return True

    def _on_seg(
        a: tuple[float, float], b: tuple[float, float], p: tuple[float, float]
    ) -> bool:
        return (
            min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
            and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])
        )

    if d1 == 0 and _on_seg(q1, q2, p1):
        return True
    if d2 == 0 and _on_seg(q1, q2, p2):
        return True
    if d3 == 0 and _on_seg(p1, p2, q1):
        return True
    if d4 == 0 and _on_seg(p1, p2, q2):
        return True
    return False


def crossed_line_inward(
    prev_pt: tuple[float, float],
    curr_pt: tuple[float, float],
    line_start: tuple[float, float],
    line_end: tuple[float, float],
    intersection_center: tuple[float, float],
) -> bool:
    """Check whether motion prev_pt -> curr_pt crosses a stop line moving INTO center.

    Using the signed side of `intersection_center` relative to `line_start -> line_end`
    ensures only vehicles entering the intersection (and not exiting on adjacent lanes)
    are counted.
    """
    if not _segments_intersect(prev_pt, curr_pt, line_start, line_end):
        return False

    center_side = _cross2d(line_start, line_end, intersection_center)
    if center_side == 0:
        raise ValueError("intersection_center cannot lie on the counting line itself.")

    prev_side = _cross2d(line_start, line_end, prev_pt)
    curr_side = _cross2d(line_start, line_end, curr_pt)

    # Entering means moving from the opposite side of center onto the same side as center
    return (prev_side * center_side <= 0) and (curr_side * center_side > 0)


def build_dense_traffic_counts(
    events: Iterable[CrossingEvent],
    duration_s: float,
    bin_size_s: float,
    source_video: str,
    directions: Sequence[str] = DIRECTIONS,
    vehicle_types: Sequence[str] = VEHICLE_TYPES,
) -> pd.DataFrame:
    """Aggregate raw CrossingEvents into a dense-grid traffic_counts DataFrame."""
    if duration_s <= 0:
        raise ValueError(f"duration_s must be > 0, got {duration_s}")
    if bin_size_s <= 0:
        raise ValueError(f"bin_size_s must be > 0, got {bin_size_s}")

    # Avoid spurious tiny trailing bin from 23.976fps rounding (e.g., 50.008s -> 50.0s)
    rem = duration_s % bin_size_s
    if duration_s > bin_size_s and 0 < rem < min(0.5, 0.05 * bin_size_s):
        effective_duration_s = duration_s - rem
    else:
        effective_duration_s = duration_s

    n_bins = max(1, int(math.ceil(effective_duration_s / bin_size_s)))
    counts: dict[tuple[int, str, str], int] = {}

    valid_dirs = set(directions)
    valid_types = set(vehicle_types)

    for ev in events:
        if ev.direction not in valid_dirs:
            raise ValueError(f"Invalid direction '{ev.direction}'; expected {directions}")
        if ev.vehicle_type not in valid_types:
            raise ValueError(
                f"Invalid vehicle_type '{ev.vehicle_type}'; expected {vehicle_types}"
            )
        if ev.timestamp_s < 0:
            raise ValueError(f"Negative timestamp_s: {ev.timestamp_s}")
        bin_idx = min(int(ev.timestamp_s // bin_size_s), n_bins - 1)
        key = (bin_idx, ev.direction, ev.vehicle_type)
        counts[key] = counts.get(key, 0) + 1

    rows: list[dict[str, object]] = []
    sorted_dirs = sorted(directions)
    sorted_types = sorted(vehicle_types)

    for bin_idx in range(n_bins):
        start_s = round(bin_idx * bin_size_s, 3)
        end_s = round(min((bin_idx + 1) * bin_size_s, effective_duration_s), 3)
        width_s = end_s - start_s
        if width_s <= 0:
            continue
        for direction in sorted_dirs:
            for vtype in sorted_types:
                c = counts.get((bin_idx, direction, vtype), 0)
                flow_vph = round(c * 3600.0 / width_s, 2)
                rows.append(
                    {
                        "time_bin_start_s": start_s,
                        "time_bin_end_s": end_s,
                        "direction": direction,
                        "vehicle_type": vtype,
                        "count": int(c),
                        "flow_veh_per_hour": flow_vph,
                        "source_video": source_video,
                    }
                )

    df = pd.DataFrame(rows, columns=TRAFFIC_COUNTS_COLUMNS)
    validate_traffic_counts_df(df)
    return df


def _check_required_columns(df: pd.DataFrame, expected: Sequence[str], name: str) -> None:
    missing = [col for col in expected if col not in df.columns]
    if missing:
        raise ValueError(f"{name} is missing required columns: {missing}")


def validate_traffic_counts_df(df: pd.DataFrame) -> None:
    """Validate Schema 1 (data/processed/traffic_counts.csv)."""
    _check_required_columns(df, TRAFFIC_COUNTS_COLUMNS, "traffic_counts")
    if df.empty:
        raise ValueError("traffic_counts DataFrame must not be empty.")
    if (df["time_bin_start_s"] < 0).any():
        raise ValueError("time_bin_start_s contains negative values.")
    if (df["time_bin_end_s"] <= df["time_bin_start_s"]).any():
        raise ValueError("time_bin_end_s must be strictly greater than time_bin_start_s.")
    bad_dirs = set(df["direction"].unique()) - set(DIRECTIONS)
    if bad_dirs:
        raise ValueError(f"Unknown direction values: {sorted(bad_dirs)}")
    bad_types = set(df["vehicle_type"].unique()) - set(VEHICLE_TYPES)
    if bad_types:
        raise ValueError(f"Unknown vehicle_type values: {sorted(bad_types)}")
    if (df["count"] < 0).any() or (df["flow_veh_per_hour"] < 0).any():
        raise ValueError("count and flow_veh_per_hour must be non-negative.")


def validate_benchmark_summary_df(df: pd.DataFrame) -> None:
    """Validate Schema 2 (data/results/benchmark_summary.csv)."""
    _check_required_columns(df, BENCHMARK_SUMMARY_COLUMNS, "benchmark_summary")
    if df.empty:
        raise ValueError("benchmark_summary DataFrame must not be empty.")
    if df["run_id"].duplicated().any():
        raise ValueError("benchmark_summary contains duplicate run_id rows.")
    for col in (
        "sim_duration_s",
        "step_length_s",
        "avg_waiting_time_s",
        "avg_queue_length_veh",
        "avg_travel_time_s",
        "throughput_veh_per_h",
        "total_arrived_vehicles",
        "phase_switches",
        "starvation_guard_triggers",
    ):
        if (df[col] < 0).any():
            raise ValueError(f"benchmark_summary column '{col}' contains negative values.")


def validate_step_metrics_df(df: pd.DataFrame) -> None:
    """Validate Schema 3 (data/results/step_metrics_<run_id>.csv)."""
    _check_required_columns(df, STEP_METRICS_COLUMNS, "step_metrics")
    if df.empty:
        raise ValueError("step_metrics DataFrame must not be empty.")
    if not df["sim_time_s"].is_monotonic_increasing:
        raise ValueError("step_metrics sim_time_s must be monotonically non-decreasing.")
    for col in (
        "total_queue_length",
        "queue_N",
        "queue_S",
        "queue_E",
        "queue_W",
        "mean_waiting_time_s",
        "mean_speed_mps",
        "vehicles_in_network",
        "cumulative_arrived",
    ):
        if (df[col] < 0).any():
            raise ValueError(f"step_metrics column '{col}' contains negative values.")


def scale_lines_for_resolution(
    lines: Mapping[str, tuple[tuple[int, int], tuple[int, int]]],
    center: tuple[float, float],
    target_width: int,
    target_height: int,
    base_width: int = 1920,
    base_height: int = 1080,
) -> tuple[dict[str, tuple[tuple[int, int], tuple[int, int]]], tuple[float, float]]:
    """Scale calibrated 1080p counting lines to another frame resolution."""
    sx = target_width / float(base_width)
    sy = target_height / float(base_height)
    scaled_lines = {
        d: (
            (int(round(p1[0] * sx)), int(round(p1[1] * sy))),
            (int(round(p2[0] * sx)), int(round(p2[1] * sy))),
        )
        for d, (p1, p2) in lines.items()
    }
    scaled_center = (center[0] * sx, center[1] * sy)
    return scaled_lines, scaled_center
