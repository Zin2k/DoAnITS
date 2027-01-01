"""Offline unit tests for WebsterOptimizer, MaxPressureOptimizer, and objective.py (W2-04)."""

from __future__ import annotations

import numpy as np
import pytest

from src.controllers import TrafficState
from src.optimization import (
    MaxPressureConfig,
    MaxPressureOptimizer,
    ObjectiveWeights,
    WebsterConfig,
    WebsterOptimizer,
    compute_kpi_improvements,
    compute_objective_score,
    optimize_parameters,
)


def test_webster_zero_flow_falls_back_to_min_green() -> None:
    opt = WebsterOptimizer(
        config=WebsterConfig(min_green=10.0, max_green=50.0, lost_time_per_phase_s=4.0)
    )
    alloc = opt.compute_allocation({0: 0.0, 2: 0.0, 4: 0.0, 6: 0.0})
    assert alloc.saturated is False
    assert alloc.total_flow_ratio == 0.0
    assert alloc.green_durations == {0: 10.0, 2: 10.0, 4: 10.0, 6: 10.0}
    assert alloc.cycle_length_s == 56.0  # 4*10 + 4*4


def test_webster_oversaturated_flow_clamps_safely() -> None:
    opt = WebsterOptimizer(
        config=WebsterConfig(
            saturation_flow_veh_per_s=0.5,
            min_cycle_s=40.0,
            max_cycle_s=120.0,
            max_flow_ratio_cap=0.85,
            min_green=10.0,
            max_green=50.0,
        )
    )
    # Total Y = (0.3 + 0.2 + 0.3 + 0.2) / 0.5 = 2.0 > 1.0 -> must not blow up or go negative
    alloc = opt.compute_allocation({0: 0.30, 2: 0.20, 4: 0.30, 6: 0.20})
    assert alloc.saturated is True
    assert alloc.total_flow_ratio == 2.0
    assert 40.0 <= alloc.cycle_length_s <= 136.0
    for phase, dur in alloc.green_durations.items():
        assert 10.0 <= dur <= 50.0, f"phase {phase} duration out of bounds: {dur}"


def test_webster_asymmetric_flow_allocates_more_green_to_heavy_approach() -> None:
    opt = WebsterOptimizer(
        config=WebsterConfig(
            saturation_flow_veh_per_s=0.5,
            min_green=10.0,
            max_green=50.0,
            max_cycle_s=120.0,
        )
    )
    # Phase 0 (N-S through) 3x heavier than Phase 4 (E-W through)
    alloc = opt.compute_allocation({0: 0.24, 2: 0.06, 4: 0.08, 6: 0.02})
    assert alloc.saturated is False
    assert alloc.green_durations[0] > alloc.green_durations[4]
    assert alloc.green_durations[4] >= alloc.green_durations[6]


def test_webster_rolling_window_observe_exact_arrivals_and_fallback() -> None:
    opt = WebsterOptimizer(
        config=WebsterConfig(rolling_window_s=60.0, ema_alpha=0.5, min_green=10.0)
    )
    # Feed 20 steps with heavy arrivals on N2J_0 (phase 0) and light arrivals on E2J_0 (phase 4)
    for t in range(20):
        opt.observe(
            TrafficState(
                sim_time=float(t),
                current_phase=0,
                elapsed_phase_time=float(t),
                lane_arrivals={
                    "N2J_0": 1 if t % 3 == 0 else 0,
                    "E2J_0": 1 if t == 0 else 0,
                },
                lane_queues={"N2J_0": 6, "E2J_0": 1},
            )
        )
    alloc_exact = opt.compute_allocation()
    assert alloc_exact.green_durations[0] > alloc_exact.green_durations[4]

    # Fallback mode (no lane_arrivals, only lane_vehicle_counts & lane_queues)
    opt.reset()
    for t in range(20):
        opt.observe(
            TrafficState(
                sim_time=float(t),
                current_phase=0,
                elapsed_phase_time=float(t),
                lane_vehicle_counts={"N2J_0": t + 1, "E2J_0": 1},
                lane_queues={"N2J_0": min(t, 12), "E2J_0": 1},
            )
        )
    alloc_fallback = opt.compute_allocation()
    assert alloc_fallback.green_durations[0] > alloc_fallback.green_durations[4]


def test_max_pressure_hysteresis_and_downstream_effect() -> None:
    mp = MaxPressureOptimizer(
        config=MaxPressureConfig(
            downstream_weight=0.5,
            switch_threshold=2.0,
            waiting_time_weight=0.0,
            saturation_flow_veh_per_s=1.0,
        )
    )
    # Phase 0 queue = 5, Phase 4 queue = 6 -> margin = 1.0 <= switch_threshold (2.0) -> keep 0
    small_margin = TrafficState(
        sim_time=15.0,
        current_phase=0,
        elapsed_phase_time=15.0,
        lane_queues={"N2J_0": 5, "E2J_0": 6},
    )
    d1 = mp.select_phase(small_margin, current_green=0)
    assert d1.should_switch is False
    assert d1.target_phase == 0
    assert d1.pressure_margin == 1.0

    # Phase 4 queue = 10 -> margin = 5.0 > 2.0 -> switch to phase 4
    large_margin = TrafficState(
        sim_time=15.0,
        current_phase=0,
        elapsed_phase_time=15.0,
        lane_queues={"N2J_0": 5, "E2J_0": 10},
    )
    d2 = mp.select_phase(large_margin, current_green=0)
    assert d2.should_switch is True
    assert d2.target_phase == 4

    # Heavy downstream congestion on phase 4 outgoing lanes lowers its pressure
    congested_downstream = TrafficState(
        sim_time=15.0,
        current_phase=0,
        elapsed_phase_time=15.0,
        lane_queues={"N2J_0": 5, "E2J_0": 10},
        outgoing_lane_queues={
            "J2N_0": 5,
            "J2W_0": 5,
            "J2W_1": 5,
            "J2S_0": 5,
            "J2E_0": 5,
            "J2E_1": 5,
        },
    )
    d3 = mp.select_phase(congested_downstream, current_green=0)
    assert d3.pressures[4] < d2.pressures[4]


def test_objective_score_kpi_improvements_and_scipy_optimizer() -> None:
    baseline = {
        "avg_waiting_time_s": 40.0,
        "avg_queue_length_veh": 10.0,
        "avg_travel_time_s": 100.0,
        "throughput_veh_per_h": 1000.0,
    }
    adaptive_better = {
        "avg_waiting_time_s": 24.0,  # -40%
        "avg_queue_length_veh": 6.0,  # -40%
        "avg_travel_time_s": 80.0,  # -20%
        "throughput_veh_per_h": 1200.0,  # +20%
    }

    j_base = compute_objective_score(baseline, baseline)
    j_better = compute_objective_score(adaptive_better, baseline)
    assert j_base == pytest.approx(0.80, abs=1e-6)
    assert j_better < j_base

    # Alias keys also work
    j_alias = compute_objective_score(
        {
            "avg_waiting_time": 40.0,
            "avg_queue_length": 10.0,
            "avg_travel_time": 100.0,
            "throughput": 1000.0,
        },
        baseline,
        weights=ObjectiveWeights(0.4, 0.3, 0.2, 0.1),
    )
    assert j_alias == pytest.approx(j_base, abs=1e-6)

    imp = compute_kpi_improvements(adaptive_better, baseline)
    assert imp == {
        "waiting_time_reduction_pct": 40.0,
        "queue_length_reduction_pct": 40.0,
        "travel_time_reduction_pct": 20.0,
        "throughput_gain_pct": 20.0,
    }

    # Verify SciPy wrapper finds minimum of (x - 3)^2 + (y - 2)^2 inside bounds
    res = optimize_parameters(
        objective_fn=lambda v: float((v[0] - 3.0) ** 2 + (v[1] - 2.0) ** 2),
        bounds=[(0.0, 10.0), (0.0, 5.0)],
        x0=np.array([8.0, 4.0]),
        method="Powell",
        maxiter=60,
    )
    assert res["best_score"] < 1e-4
    assert res["best_params"][0] == pytest.approx(3.0, abs=1e-2)
    assert res["best_params"][1] == pytest.approx(2.0, abs=1e-2)
