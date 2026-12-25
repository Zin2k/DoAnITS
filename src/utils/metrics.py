"""Small reusable helpers for traffic performance metrics."""
from typing import Iterable, Mapping, Any


def average(values: Iterable[float]) -> float:
    """Return the arithmetic mean; return 0.0 for an empty collection."""
    numbers = list(values)
    if not numbers:
        return 0.0
    return float(sum(numbers) / len(numbers))


def summarize_metrics(records: Iterable[Mapping[str, Any]]) -> dict:
    """Summarize per-step traffic measurements.

    Expected optional keys:
    waiting_time, queue_length, travel_time, throughput.
    Missing metrics are ignored. Throughput is summed; other metrics are
    averaged. The caller is responsible for supplying consistent units.
    """
    rows = list(records)
    keys = ("waiting_time", "queue_length", "travel_time")
    result = {
        "sample_count": len(rows),
        "average_waiting_time": average(
            row["waiting_time"] for row in rows if row.get("waiting_time") is not None
        ),
        "average_queue_length": average(
            row["queue_length"] for row in rows if row.get("queue_length") is not None
        ),
        "average_travel_time": average(
            row["travel_time"] for row in rows if row.get("travel_time") is not None
        ),
        "throughput": sum(
            row.get("throughput", 0) or 0 for row in rows
        ),
    }
    return result
