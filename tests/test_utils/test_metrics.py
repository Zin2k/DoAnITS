from src.utils.metrics import average, summarize_metrics


def test_average():
    assert average([2, 4, 6]) == 4.0


def test_average_empty():
    assert average([]) == 0.0


def test_summarize_metrics():
    result = summarize_metrics([
        {"waiting_time": 10, "queue_length": 4, "travel_time": 20, "throughput": 3},
        {"waiting_time": 20, "queue_length": 6, "travel_time": 30, "throughput": 5},
    ])
    assert result["sample_count"] == 2
    assert result["average_waiting_time"] == 15
    assert result["average_queue_length"] == 5
    assert result["average_travel_time"] == 25
    assert result["throughput"] == 8


def test_summarize_metrics_handles_missing_values():
    result = summarize_metrics([{"waiting_time": 8}, {"waiting_time": None}])
    assert result["average_waiting_time"] == 8
    assert result["throughput"] == 0
