"""Unit tests and live SUMO smoke tests for AdaptiveController (W2-04)."""

from __future__ import annotations

import os
from pathlib import Path
import shutil

import pytest

from src.controllers import AdaptiveController, TrafficState
from src.simulation import SumoRunner
from src.utils.config_loader import load_project_config

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SIM_CFG_PATH = PROJECT_ROOT / "config" / "simulation_config.yaml"
CTRL_CFG_PATH = PROJECT_ROOT / "config" / "controller_config.yaml"


def _has_sumo_binary() -> bool:
    if shutil.which("sumo") is not None:
        return True
    sumo_home = os.environ.get("SUMO_HOME")
    if sumo_home:
        exe = "sumo.exe" if os.name == "nt" else "sumo"
        if (Path(sumo_home) / "bin" / exe).is_file():
            return True
    return False


def _run_asymmetric_offline(strategy: str, steps: int = 160) -> AdaptiveController:
    """Simulate an asymmetric N-S heavy / E-W light demand offline."""
    loaded = load_project_config(SIM_CFG_PATH, CTRL_CFG_PATH)
    ctrl = AdaptiveController(loaded["controller"], strategy=strategy)
    ctrl.reset()

    current_phase = 0
    elapsed = 0.0
    # Persistent heavy queues on phase 0 (N2J_0, S2J_0), light queues on phase 4 (E2J_0)
    queues = {
        "N2J_0": 12,
        "N2J_1": 10,
        "S2J_0": 11,
        "S2J_1": 9,
        "N2J_2": 2,
        "S2J_2": 2,
        "E2J_0": 2,
        "E2J_1": 1,
        "W2J_0": 2,
        "W2J_1": 1,
        "E2J_2": 1,
        "W2J_2": 1,
    }
    arrivals = {
        "N2J_0": 1,
        "S2J_0": 1,
        "E2J_0": 0,
        "W2J_0": 0,
    }

    for step in range(steps):
        # Slightly drain the currently served phase so switching happens naturally
        active_lanes = ctrl.incoming_lanes.get(current_phase, ())
        step_queues = dict(queues)
        for lane in active_lanes:
            step_queues[lane] = max(0, step_queues.get(lane, 0) - min(int(elapsed), 8))

        state = TrafficState(
            sim_time=float(step),
            current_phase=current_phase,
            elapsed_phase_time=elapsed,
            step_length=1.0,
            lane_queues=step_queues,
            lane_vehicle_counts=step_queues,
            lane_waiting_times={k: float(v * 3) for k, v in step_queues.items()},
            lane_arrivals={k: (v if step % 3 == 0 else 0) for k, v in arrivals.items()},
        )
        action = ctrl.select_action(state)
        if action.should_switch:
            current_phase = action.target_phase
            elapsed = 1.0
        else:
            elapsed += 1.0

    return ctrl


def test_adaptive_reads_project_yaml_and_validates_strategy() -> None:
    loaded = load_project_config(SIM_CFG_PATH, CTRL_CFG_PATH)
    ctrl = AdaptiveController(loaded["controller"])

    assert ctrl.controller_mode == "adaptive"
    assert ctrl.strategy == "max_pressure"
    assert ctrl.min_green == 10.0
    assert ctrl.max_green == 50.0
    assert ctrl.yellow_time == 3.0
    assert ctrl.all_red_time == 1.0
    assert ctrl.all_red_map == {0: 8, 2: 9, 4: 10, 6: 11}

    with pytest.raises(ValueError, match="Unsupported adaptive strategy"):
        AdaptiveController(loaded["controller"], strategy="unknown_algo")


@pytest.mark.parametrize("strategy", ["max_pressure", "webster", "hybrid"])
def test_adaptive_strategies_favor_heavy_approach_and_respect_safety(
    strategy: str,
) -> None:
    ctrl = _run_asymmetric_offline(strategy=strategy, steps=180)
    snap = ctrl.get_metrics_snapshot()

    assert set(snap.keys()) == {
        "phase_switches",
        "avg_green_duration_s",
        "avg_green_duration_by_phase",
        "total_green_time_by_phase",
        "starvation_guard_triggers",
    }
    assert snap["phase_switches"] >= 2
    totals = snap["total_green_time_by_phase"]
    assert isinstance(totals, dict)
    # Heavy N-S through phase (0) receives strictly more green time than light E-W left (6)
    assert totals[0] > totals[6]

    ctrl.reset()
    reset_snap = ctrl.get_metrics_snapshot()
    assert reset_snap["phase_switches"] == 0
    assert reset_snap["avg_green_duration_s"] == 0.0


def test_adaptive_never_skips_yellow_and_all_red() -> None:
    loaded = load_project_config(SIM_CFG_PATH, CTRL_CFG_PATH)
    ctrl = AdaptiveController(loaded["controller"], strategy="max_pressure")

    # Force immediate switch at elapsed == min_green from phase 0 -> phase 4
    heavy_ew = TrafficState(
        sim_time=10.0,
        current_phase=0,
        elapsed_phase_time=10.0,
        lane_queues={"N2J_0": 0, "E2J_0": 20, "W2J_0": 20},
    )
    a0 = ctrl.select_action(heavy_ew)
    assert a0.target_phase == 1  # yellow for phase 0
    assert a0.reason == "max_pressure_switch"

    phases = [a0.target_phase]
    cur = a0.target_phase
    for t in range(11, 15):
        a = ctrl.select_action(
            TrafficState(
                sim_time=float(t),
                current_phase=cur,
                elapsed_phase_time=1.0,
                lane_queues={"N2J_0": 0, "E2J_0": 20, "W2J_0": 20},
            )
        )
        phases.append(a.target_phase)
        cur = a.target_phase

    # Must follow 1 (3s yellow) -> 8 (1s all-red) -> 4 (green)
    assert phases == [1, 1, 1, 8, 4]


@pytest.mark.skipif(not _has_sumo_binary(), reason="SUMO binary not installed")
@pytest.mark.parametrize("strategy", ["max_pressure", "webster", "hybrid"])
def test_adaptive_live_sumo_smoke_tests(
    monkeypatch: pytest.MonkeyPatch, strategy: str
) -> None:
    """Verify all 3 adaptive strategies run cleanly inside real headless SUMO."""
    monkeypatch.chdir(PROJECT_ROOT)
    loaded = load_project_config(SIM_CFG_PATH, CTRL_CFG_PATH)
    ctrl = AdaptiveController(loaded["controller"], strategy=strategy)

    runner = SumoRunner(
        config=loaded["simulation"],
        gui=False,
        max_steps=200,
        backend="traci",
        additional_args=["--no-warnings", "true"],
    )
    summary = runner.run(controller=ctrl, max_steps=200)
    snap = ctrl.get_metrics_snapshot()

    assert summary["steps_executed"] == 200
    assert summary["final_sim_time"] == 200.0
    assert snap["phase_switches"] >= 2
    assert snap["avg_green_duration_s"] >= 10.0
