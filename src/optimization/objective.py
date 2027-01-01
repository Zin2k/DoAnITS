"""Multi-objective KPI cost function and hyperparameter optimization helpers (W2-04 / W3-02).

KPI column names are aligned with ``docs/architecture/vision_and_kpi_schema.md`` (W1-05)
and ``docs/architecture/algorithm_design_and_controller_contract.md`` (W1-04):
- ``avg_waiting_time_s`` (lower is better)
- ``avg_queue_length_veh`` (lower is better)
- ``avg_travel_time_s`` (lower is better)
- ``throughput_veh_per_h`` (higher is better)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping, Sequence

import numpy as np
from scipy.optimize import minimize


@dataclass
class ObjectiveWeights:
    """Normalized weights for the 4-KPI composite objective J(theta)."""

    w_waiting_time: float = 0.40
    w_queue_length: float = 0.30
    w_travel_time: float = 0.20
    w_throughput: float = 0.10

    def __post_init__(self) -> None:
        weights = (
            self.w_waiting_time,
            self.w_queue_length,
            self.w_travel_time,
            self.w_throughput,
        )
        if any(w < 0 for w in weights):
            raise ValueError(f"All objective weights must be >= 0, got {weights}")
        if sum(weights) <= 0:
            raise ValueError("Sum of objective weights must be > 0.")

    def normalized(self) -> ObjectiveWeights:
        """Return a copy whose weights sum to 1.0."""
        total = (
            self.w_waiting_time
            + self.w_queue_length
            + self.w_travel_time
            + self.w_throughput
        )
        return ObjectiveWeights(
            w_waiting_time=self.w_waiting_time / total,
            w_queue_length=self.w_queue_length / total,
            w_travel_time=self.w_travel_time / total,
            w_throughput=self.w_throughput / total,
        )

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any] | None = None) -> ObjectiveWeights:
        """Build ObjectiveWeights from a YAML dictionary."""
        data = dict(raw) if raw else {}
        return cls(
            w_waiting_time=float(data.get("w_waiting_time", 0.40)),
            w_queue_length=float(data.get("w_queue_length", 0.30)),
            w_travel_time=float(data.get("w_travel_time", 0.20)),
            w_throughput=float(data.get("w_throughput", 0.10)),
        )


def _extract_kpi(data: Mapping[str, Any], primary: str, *aliases: str) -> float:
    for key in (primary, *aliases):
        if key in data and data[key] is not None:
            return float(data[key])
    raise KeyError(f"Missing required KPI key '{primary}' (aliases: {aliases})")


def compute_objective_score(
    metrics: Mapping[str, Any],
    baseline: Mapping[str, Any],
    weights: ObjectiveWeights | Mapping[str, Any] | None = None,
    eps: float = 1e-6,
) -> float:
    """Compute dimensionless baseline-normalized cost ``J(theta)`` (lower is better).

    ``J(theta) = w_wait * (T_wait / T_wait_ref)
               + w_queue * (Q / Q_ref)
               + w_travel * (T_travel / T_travel_ref)
               - w_tp * (TP / TP_ref)``
    """
    if eps <= 0:
        raise ValueError(f"eps must be > 0, got {eps}")

    if weights is None:
        w = ObjectiveWeights().normalized()
    elif isinstance(weights, ObjectiveWeights):
        w = weights.normalized()
    else:
        w = ObjectiveWeights.from_mapping(weights).normalized()

    wait = _extract_kpi(
        metrics, "avg_waiting_time_s", "avg_waiting_time", "average_waiting_time"
    )
    queue = _extract_kpi(
        metrics, "avg_queue_length_veh", "avg_queue_length", "average_queue_length"
    )
    travel = _extract_kpi(
        metrics, "avg_travel_time_s", "avg_travel_time", "average_travel_time"
    )
    tp = _extract_kpi(metrics, "throughput_veh_per_h", "throughput")

    ref_wait = _extract_kpi(
        baseline, "avg_waiting_time_s", "avg_waiting_time", "average_waiting_time"
    )
    ref_queue = _extract_kpi(
        baseline, "avg_queue_length_veh", "avg_queue_length", "average_queue_length"
    )
    ref_travel = _extract_kpi(
        baseline, "avg_travel_time_s", "avg_travel_time", "average_travel_time"
    )
    ref_tp = _extract_kpi(baseline, "throughput_veh_per_h", "throughput")

    score = (
        w.w_waiting_time * (wait / max(ref_wait, eps))
        + w.w_queue_length * (queue / max(ref_queue, eps))
        + w.w_travel_time * (travel / max(ref_travel, eps))
        - w.w_throughput * (tp / max(ref_tp, eps))
    )
    return round(float(score), 6)


def compute_kpi_improvements(
    metrics: Mapping[str, Any],
    baseline: Mapping[str, Any],
    eps: float = 1e-6,
) -> dict[str, float]:
    """Compute percentage KPI improvements of ``metrics`` over ``baseline``."""
    wait = _extract_kpi(
        metrics, "avg_waiting_time_s", "avg_waiting_time", "average_waiting_time"
    )
    queue = _extract_kpi(
        metrics, "avg_queue_length_veh", "avg_queue_length", "average_queue_length"
    )
    travel = _extract_kpi(
        metrics, "avg_travel_time_s", "avg_travel_time", "average_travel_time"
    )
    tp = _extract_kpi(metrics, "throughput_veh_per_h", "throughput")

    ref_wait = _extract_kpi(
        baseline, "avg_waiting_time_s", "avg_waiting_time", "average_waiting_time"
    )
    ref_queue = _extract_kpi(
        baseline, "avg_queue_length_veh", "avg_queue_length", "average_queue_length"
    )
    ref_travel = _extract_kpi(
        baseline, "avg_travel_time_s", "avg_travel_time", "average_travel_time"
    )
    ref_tp = _extract_kpi(baseline, "throughput_veh_per_h", "throughput")

    return {
        "waiting_time_reduction_pct": round(
            (ref_wait - wait) / max(ref_wait, eps) * 100.0, 2
        ),
        "queue_length_reduction_pct": round(
            (ref_queue - queue) / max(ref_queue, eps) * 100.0, 2
        ),
        "travel_time_reduction_pct": round(
            (ref_travel - travel) / max(ref_travel, eps) * 100.0, 2
        ),
        "throughput_gain_pct": round((tp - ref_tp) / max(ref_tp, eps) * 100.0, 2),
    }


def optimize_parameters(
    objective_fn: Callable[[np.ndarray], float],
    bounds: Sequence[tuple[float, float]],
    x0: Sequence[float] | None = None,
    method: str = "Powell",
    maxiter: int = 50,
) -> dict[str, Any]:
    """Minimize ``objective_fn`` within parameter ``bounds`` using SciPy.

    Intended for offline hyperparameter tuning in ``W3-02``.
    """
    if not bounds:
        raise ValueError("bounds must contain at least one (low, high) pair.")
    for low, high in bounds:
        if high < low:
            raise ValueError(f"Invalid bound ({low}, {high}): high < low.")

    lows = np.array([b[0] for b in bounds], dtype=float)
    highs = np.array([b[1] for b in bounds], dtype=float)

    if x0 is None:
        init = 0.5 * (lows + highs)
    else:
        init = np.clip(np.asarray(x0, dtype=float), lows, highs)
        if init.shape != lows.shape:
            raise ValueError(
                f"x0 length ({init.size}) does not match bounds length ({lows.size})."
            )

    def _clamped_obj(vec: np.ndarray) -> float:
        clipped = np.clip(vec, lows, highs)
        penalty = float(np.sum((vec - clipped) ** 2)) * 1e6
        return float(objective_fn(clipped)) + penalty

    result = minimize(
        _clamped_obj,
        x0=init,
        method=method,
        bounds=(
            list(bounds)
            if method in {"Powell", "L-BFGS-B", "TNC", "SLSQP", "Nelder-Mead"}
            else None
        ),
        options={"maxiter": int(maxiter)},
    )
    best_x = np.clip(np.asarray(result.x, dtype=float), lows, highs)
    return {
        "best_params": [float(v) for v in best_x],
        "best_score": float(objective_fn(best_x)),
        "success": bool(result.success),
        "nit": int(getattr(result, "nit", 0)),
        "nfev": int(getattr(result, "nfev", 0)),
        "message": str(result.message),
    }
