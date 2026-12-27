"""Small reusable helpers for traffic performance metrics."""
from typing import Iterable, Mapping, Any


def average(values: Iterable[float]) -> float:
    """Return the arithmetic mean; return 0.0 for an empty collection."""
    numbers = list(values)
    if not numbers:
        return 0.0
    return float(sum(numbers) / len(numbers))


def _first_present(row: Mapping[str, Any], *keys: str) -> Any:
    """Return the first non-None value matching any of ``keys``."""
    for key in keys:
        if row.get(key) is not None:
            return row[key]
    return None


def summarize_metrics(records: Iterable[Mapping[str, Any]]) -> dict:
    """Summarize per-step traffic measurements using project KPI schema keys.

    Output keys match ``docs/architecture/vision_and_kpi_schema.md`` (W1-05)
    and ``docs/architecture/algorithm_design_and_controller_contract.md`` (W1-04):
    ``avg_waiting_time_s``, ``avg_queue_length_veh``, ``avg_travel_time_s``,
    and ``throughput_veh_per_h``.
    """
    rows = list(records)
    waiting_vals = [
        v for row in rows
        if (v := _first_present(row, "avg_waiting_time_s", "waiting_time")) is not None
    ]
    queue_vals = [
        v for row in rows
        if (v := _first_present(row, "avg_queue_length_veh", "queue_length")) is not None
    ]
    travel_vals = [
        v for row in rows
        if (v := _first_present(row, "avg_travel_time_s", "travel_time")) is not None
    ]
    throughput_vals = [
        v for row in rows
        if (v := _first_present(row, "throughput_veh_per_h", "throughput")) is not None
    ]

    return {
        "sample_count": len(rows),
        "avg_waiting_time_s": average(waiting_vals),
        "avg_queue_length_veh": average(queue_vals),
        "avg_travel_time_s": average(travel_vals),
        "throughput_veh_per_h": float(sum(throughput_vals)) if throughput_vals else 0.0,
    }
