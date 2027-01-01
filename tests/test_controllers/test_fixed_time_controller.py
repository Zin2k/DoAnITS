"""Unit tests and live SUMO smoke test for FixedTimeController (W2-02)."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
from typing import Any

import pytest

from src.controllers import FixedTimeController, TrafficState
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


def _run_offline_steps(
    ctrl: FixedTimeController, total_steps: int, initial_phase: int = 0
) -> list[tuple[int, int, str]]:
    """Simulate a step=1s loop matching SumoRunner.run() timing."""
    ctrl.reset()
    current_phase = initial_phase
    elapsed = 0.0
    trace: list[tuple[int, int, str]] = []

    for step in range(total_steps):
        state = TrafficState(
            sim_time=float(step),
            current_phase=current_phase,
            elapsed_phase_time=elapsed,
            step_length=1.0,
        )
        action = ctrl.select_action(state)
        trace.append((step, action.target_phase, action.reason))
        if action.should_switch:
            current_phase = action.target_phase
            elapsed = 1.0
        else:
            elapsed += 1.0
    return trace


def test_explicit_green_durations_full_4phase_cycle() -> None:
    cfg: dict[str, Any] = {
        "controller": {
            "tls_id": "J0",
            "safety": {
                "min_green": 10.0,
                "max_green": 45.0,
                "yellow_time": 3.0,
                "all_red_time": 1.0,
            },
            "fixed_time": {
                "green_durations": {"0": 12.0, "2": 10.0, "4": 12.0, "6": 10.0}
            },
        }
    }
    ctrl = FixedTimeController(cfg)
    assert ctrl.green_durations == {0: 12.0, 2: 10.0, 4: 12.0, 6: 10.0}
    # 12+10+12+10 green + 4*(3+1) clearance = 60s
    assert ctrl.cycle_length_s == 60.0
    assert ctrl.get_green_duration_hint(0) == 12.0
    assert ctrl.get_green_duration_hint(2) == 10.0

    # Run 61 steps: t=0..59 is one full cycle, t=60 returns to phase 0
    trace = _run_offline_steps(ctrl, total_steps=61, initial_phase=0)
    phases = [p for _, p, _ in trace]

    # Phase 0 (12s) -> Y1 (3s) -> AR8 (1s) -> P2 (10s) -> Y3 (3s) -> AR9 (1s)
    # -> P4 (12s) -> Y5 (3s) -> AR10 (1s) -> P6 (10s) -> Y7 (3s) -> AR11 (1s) -> P0
    expected = (
        [0] * 12
        + [1] * 3
        + [8] * 1
        + [2] * 10
        + [3] * 3
        + [9] * 1
        + [4] * 12
        + [5] * 3
        + [10] * 1
        + [6] * 10
        + [7] * 3
        + [11] * 1
        + [0]
    )
    assert phases == expected

    snap = ctrl.get_metrics_snapshot()
    assert snap["phase_switches"] == 4
    assert snap["starvation_guard_triggers"] == 0
    assert snap["total_green_time_by_phase"] == {0: 13.0, 2: 10.0, 4: 12.0, 6: 10.0}


def test_project_yaml_cycle_length_split_and_exact_90s_cycle() -> None:
    loaded = load_project_config(SIM_CFG_PATH, CTRL_CFG_PATH)
    ctrl = FixedTimeController(loaded["controller"])

    assert ctrl.controller_mode == "fixed_time"
    assert ctrl.min_green == 10.0
    assert ctrl.max_green == 45.0
    assert ctrl.yellow_time == 3.0
    assert ctrl.all_red_time == 1.0
    # cycle_length=90, clearance=4*(3+1)=16 -> green budget=74 split 2:1:2:1 -> 25/12/25/12
    assert ctrl.green_durations == {0: 25.0, 2: 12.0, 4: 25.0, 6: 12.0}
    assert ctrl.cycle_length_s == 90.0

    # Verify one full 90-second cycle returns to phase 0 at step 90
    trace = _run_offline_steps(ctrl, total_steps=91, initial_phase=0)
    assert trace[0][1] == 0
    assert trace[25][1] == 1  # yellow after 25s of phase 0
    assert trace[28][1] == 8  # all-red after 3s of yellow
    assert trace[29][1] == 2  # phase 2 green
    assert trace[90][1] == 0  # back to phase 0 at exactly t=90s


def test_fixed_time_ignores_controller_default_adaptive() -> None:
    cfg = {
        "controller": {"default": "adaptive"},
        "fixed_time": {
            "cycle_length": 90,
            "green_min": 10,
            "green_max": 45,
            "yellow": 3,
            "all_red": 1,
        },
        "adaptive": {"green_min": 10, "green_max": 50, "yellow": 3, "all_red": 1},
    }
    ctrl = FixedTimeController(cfg)
    assert ctrl.controller_mode == "fixed_time"
    assert ctrl.max_green == 45.0


def test_fixed_time_validation_errors() -> None:
    with pytest.raises(ValueError, match="missing entries"):
        FixedTimeController(
            {"fixed_time": {"green_durations": {0: 20.0, 2: 15.0, 4: 20.0}}}
        )

    with pytest.raises(ValueError, match="must lie within"):
        FixedTimeController(
            {
                "safety": {"min_green": 10.0, "max_green": 30.0},
                "fixed_time": {"green_durations": {0: 35.0, 2: 15.0, 4: 20.0, 6: 15.0}},
            }
        )

    with pytest.raises(ValueError, match="must exceed total clearance"):
        FixedTimeController(
            {
                "fixed_time": {
                    "cycle_length": 16,
                    "green_min": 10,
                    "green_max": 45,
                    "yellow": 3,
                    "all_red": 1,
                }
            }
        )

    with pytest.raises(ValueError, match="phase_weights"):
        FixedTimeController(
            {
                "fixed_time": {
                    "cycle_length": 90,
                    "phase_weights": {0: 0.0, 2: 1.0, 4: 1.0, 6: 1.0},
                }
            }
        )


def test_fixed_time_legacy_decide_interface() -> None:
    cfg = {
        "safety": {"min_green": 10.0, "max_green": 45.0, "yellow_time": 3.0},
        "phases": {"green_phases": [0, 1], "manage_yellow_internally": False},
        "fixed_time": {"green_durations": {0: 10.0, 1: 15.0}},
    }
    ctrl = FixedTimeController(cfg)
    keep = ctrl.decide({"sim_time": 5.0, "current_phase": 0, "phase_elapsed": 5.0})
    assert keep["action"] == "KEEP"
    assert keep["next_phase"] == 0

    switch = ctrl.decide({"sim_time": 10.0, "current_phase": 0, "phase_elapsed": 10.0})
    assert switch["action"] == "SWITCH"
    assert switch["next_phase"] == 1
    assert switch["reason"] == "fixed_cycle"


@pytest.mark.skipif(not _has_sumo_binary(), reason="SUMO binary not installed")
def test_fixed_time_live_sumo_smoke_test(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run FixedTimeController inside real headless SUMO via SumoRunner (W1-06 + W2-02)."""
    # Keep relative ASCII path so SUMO CLI works even inside non-ASCII Windows folders.
    monkeypatch.chdir(PROJECT_ROOT)
    loaded = load_project_config(SIM_CFG_PATH, CTRL_CFG_PATH)
    sim_cfg = dict(loaded["simulation"])

    ctrl = FixedTimeController(loaded["controller"])
    runner = SumoRunner(
        config=sim_cfg,
        gui=False,
        max_steps=200,
        backend="traci",
        additional_args=["--no-warnings", "true"],
    )

    summary = runner.run(controller=ctrl, max_steps=200)
    snap = ctrl.get_metrics_snapshot()

    assert summary["steps_executed"] == 200
    assert summary["final_sim_time"] == 200.0
    # 200s covers >2 full 90s cycles -> all 4 green phases must have been served
    assert snap["phase_switches"] >= 8
    assert snap["starvation_guard_triggers"] == 0
    for phase in (0, 2, 4, 6):
        assert snap["total_green_time_by_phase"][phase] > 0.0
