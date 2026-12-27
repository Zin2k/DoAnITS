"""Offline unit tests for BaseController, TrafficState, and ControlAction (W1-04)."""

from __future__ import annotations

from typing import Any

import pytest

from src.controllers import (
    DEFAULT_ALL_RED_MAP,
    DEFAULT_INCOMING_LANES,
    BaseController,
    ControlAction,
    SignalState,
    TrafficState,
)


class StubController(BaseController):
    """Minimal concrete controller returning a caller-controlled target green phase."""

    def __init__(
        self,
        config: dict[str, Any],
        target_phase: int = 0,
        controller_mode: str | None = None,
    ) -> None:
        self.desired_phase = target_phase
        self.custom_reason = ""
        self.custom_debug: dict[str, float] = {}
        self.reset_calls = 0
        super().__init__(config, controller_mode=controller_mode)

    def _on_reset(self) -> None:
        self.reset_calls += 1

    def _decide_next_green_phase(self, state: TrafficState) -> int:
        if self.custom_reason or self.custom_debug:
            self._set_decision_context(self.custom_reason, self.custom_debug)
        return self.desired_phase


def _default_config(**overrides: Any) -> dict[str, Any]:
    cfg: dict[str, Any] = {
        "controller": {
            "tls_id": "J0",
            "safety": {
                "min_green": 10.0,
                "max_green": 30.0,
                "yellow_time": 3.0,
                "all_red_time": 0.0,
                "max_wait_without_green": 60.0,
            },
            "phases": {
                "green_phases": [0, 2, 4, 6],
                "yellow_map": {"0": 1, "2": 3, "4": 5, "6": 7},
                "incoming_lanes": {
                    "0": ["N2J_0", "S2J_0"],
                    "2": ["N2J_1", "S2J_1"],
                    "4": ["E2J_0", "W2J_0"],
                    "6": ["E2J_1", "W2J_1"],
                },
            },
        }
    }
    for key, value in overrides.items():
        if key in ("safety", "phases"):
            cfg["controller"][key].update(value)
        else:
            cfg["controller"][key] = value
    return cfg


def _state(
    sim_time: float,
    phase: int,
    elapsed: float,
    step_length: float = 1.0,
    lane_queues: dict[str, int] | None = None,
) -> TrafficState:
    return TrafficState(
        sim_time=sim_time,
        current_phase=phase,
        elapsed_phase_time=elapsed,
        step_length=step_length,
        lane_queues=lane_queues or {},
    )


def test_config_validation_and_wrapped_or_unwrapped_dicts() -> None:
    wrapped = StubController(_default_config())
    assert wrapped.tls_id == "J0"
    assert wrapped.yellow_map == {0: 1, 2: 3, 4: 5, 6: 7}

    unwrapped_cfg = _default_config()["controller"]
    unwrapped = StubController(unwrapped_cfg)
    assert unwrapped.green_phases == (0, 2, 4, 6)

    with pytest.raises(ValueError, match="min_green"):
        StubController(_default_config(safety={"min_green": 0.0}))

    with pytest.raises(ValueError, match="max_green"):
        StubController(_default_config(safety={"min_green": 20.0, "max_green": 10.0}))

    with pytest.raises(ValueError, match="Missing yellow_map"):
        StubController(_default_config(phases={"yellow_map": {0: 1, 2: 3, 4: 5}}))

    with pytest.raises(ValueError, match="collide"):
        StubController(_default_config(phases={"yellow_map": {0: 1, 2: 3, 4: 5, 6: 0}}))

    with pytest.raises(ValueError, match="all_red_phase"):
        StubController(
            {
                "safety": {"all_red_time": 2.0},
                "phases": {"green_phases": [0, 2], "yellow_map": {0: 1, 2: 3}},
            }
        )


def test_traffic_state_from_dict_supports_both_schemas() -> None:
    w104 = TrafficState.from_dict(
        {
            "sim_time": 12.0,
            "current_phase": 0,
            "elapsed_phase_time": 5.0,
            "lane_queues": {"N2J_0": 4},
        }
    )
    assert w104.elapsed_phase_time == 5.0
    assert w104.lane_queues == {"N2J_0": 4}

    w101 = TrafficState.from_dict(
        {
            "sim_time": 12.0,
            "current_phase": 2,
            "phase_elapsed": 7.0,
            "queue_by_direction": {"N": 3, "S": 5},
        }
    )
    assert w101.elapsed_phase_time == 7.0
    assert w101.queue_by_direction == {"N": 3, "S": 5}

    with pytest.raises(KeyError, match="elapsed_phase_time"):
        TrafficState.from_dict({"sim_time": 0.0, "current_phase": 0})

    with pytest.raises(ValueError, match="step_length"):
        TrafficState(
            sim_time=0.0, current_phase=0, elapsed_phase_time=0.0, step_length=0
        )


def test_min_green_lock_prevents_premature_switch() -> None:
    ctrl = StubController(_default_config(), target_phase=4)

    for t in range(10):
        action = ctrl.select_action(_state(sim_time=t, phase=0, elapsed=t))
        assert action.target_phase == 0
        assert action.should_switch is False
        assert action.reason == "min_green_lock"

    # At elapsed == min_green (10.0), switching starts via yellow phase 1
    action = ctrl.select_action(_state(sim_time=10, phase=0, elapsed=10))
    assert action.target_phase == 1
    assert action.should_switch is True
    assert action.reason == "controller_switch"


def test_mandatory_yellow_transition_before_next_green() -> None:
    ctrl = StubController(_default_config(), target_phase=4)

    # Start switching at elapsed == min_green
    a0 = ctrl.select_action(_state(sim_time=10, phase=0, elapsed=10))
    assert a0 == ControlAction(
        target_phase=1,
        should_switch=True,
        phase_duration_hint=3.0,
        reason="controller_switch",
        debug_info={},
    )

    # Yellow ticks: t=11 (elapsed yellow=1), t=12 (elapsed yellow=2)
    a1 = ctrl.select_action(_state(sim_time=11, phase=1, elapsed=1))
    assert a1.target_phase == 1
    assert a1.should_switch is False
    assert a1.reason == "yellow_clearance"

    a2 = ctrl.select_action(_state(sim_time=12, phase=1, elapsed=2))
    assert a2.target_phase == 1
    assert a2.should_switch is False
    assert a2.reason == "yellow_clearance"

    # t=13 (elapsed yellow=3 == yellow_time): switches to green phase 4
    a3 = ctrl.select_action(_state(sim_time=13, phase=1, elapsed=3))
    assert a3.target_phase == 4
    assert a3.should_switch is True
    assert a3.reason == "transition_to_green"


def test_optional_all_red_clearance_transition() -> None:
    cfg = _default_config(
        safety={"yellow_time": 2.0, "all_red_time": 2.0},
        phases={"all_red_phase": 8},
    )
    ctrl = StubController(cfg, target_phase=4)

    seq = []
    # Trigger switch from phase 0 -> 4
    a = ctrl.select_action(_state(sim_time=10, phase=0, elapsed=10))
    seq.append((a.target_phase, a.reason))
    current_phase = a.target_phase

    for t in range(11, 15):
        a = ctrl.select_action(_state(sim_time=t, phase=current_phase, elapsed=0))
        seq.append((a.target_phase, a.reason))
        current_phase = a.target_phase

    assert seq == [
        (1, "controller_switch"),  # yellow start (t=10)
        (1, "yellow_clearance"),  # yellow tick (t=11)
        (8, "all_red_clearance"),  # all-red start (t=12)
        (8, "all_red_clearance"),  # all-red tick (t=13)
        (4, "transition_to_green"),  # green 4 (t=14)
    ]


def test_max_green_forces_switch_to_highest_queue_or_cyclic() -> None:
    ctrl = StubController(_default_config(safety={"max_green": 20.0}), target_phase=0)
    queues = {"E2J_0": 2, "W2J_0": 1, "E2J_1": 6, "W2J_1": 4}

    # First call initializes on phase 0 with elapsed >= max_green
    action = ctrl.select_action(
        _state(sim_time=20, phase=0, elapsed=20, lane_queues=queues)
    )
    assert action.target_phase == 1  # yellow for phase 0
    assert action.reason == "max_green_forced"
    assert ctrl._pending_green_phase == 6  # highest queue (6 + 4 = 10)

    # Empty queues fall back to round-robin next phase (0 -> 2)
    ctrl.reset()
    action_cyclic = ctrl.select_action(_state(sim_time=20, phase=0, elapsed=20))
    assert action_cyclic.target_phase == 1
    assert action_cyclic.reason == "max_green_forced"
    assert ctrl._pending_green_phase == 2


def test_starvation_guard_overrides_subclass_decision() -> None:
    cfg = _default_config(
        safety={"min_green": 10.0, "max_green": 60.0, "max_wait_without_green": 15.0}
    )
    ctrl = StubController(cfg, target_phase=0)

    # Run 15 steps on phase 0 so phase 6 waits 15s with queue > 0
    triggered = None
    for t in range(16):
        action = ctrl.select_action(
            _state(sim_time=t, phase=0, elapsed=t, lane_queues={"E2J_1": 3})
        )
        if action.reason == "starvation_guard":
            triggered = action
            break

    assert triggered is not None
    assert triggered.target_phase == 1
    assert ctrl._pending_green_phase == 6
    assert ctrl.get_metrics_snapshot()["starvation_guard_triggers"] == 1


def test_legacy_adapter_and_external_yellow_mode() -> None:
    cfg = {
        "tls_id": "J0",
        "safety": {"min_green": 5.0, "max_green": 20.0, "yellow_time": 3.0},
        "phases": {
            "green_phases": [0, 1, 2, 3],
            "manage_yellow_internally": False,
            "phase_directions": {0: ["N", "S"], 1: ["N", "S"], 2: ["E", "W"]},
        },
    }
    ctrl = StubController(cfg, target_phase=2)

    keep = ctrl.decide(
        {
            "sim_time": 2.0,
            "current_phase": 0,
            "phase_elapsed": 2.0,
            "queue_by_direction": {"N": 1, "S": 1, "E": 5, "W": 4},
        }
    )
    assert keep["action"] == "KEEP"
    assert keep["next_phase"] == 0
    assert (
        ctrl.get_phase_queue(
            TrafficState.from_dict(
                {
                    "sim_time": 2.0,
                    "current_phase": 0,
                    "phase_elapsed": 2.0,
                    "queue_by_direction": {"N": 1, "S": 1, "E": 5, "W": 4},
                }
            ),
            2,
        )
        == 9
    )

    switch = ctrl.decide(
        {
            "sim_time": 6.0,
            "current_phase": 0,
            "phase_elapsed": 6.0,
            "queue_by_direction": {"N": 0, "S": 0, "E": 5, "W": 4},
        }
    )
    assert switch["action"] == "SWITCH"
    assert switch["next_phase"] == 2
    assert switch["reason"] == "controller_switch"


def test_metrics_snapshot_and_reset() -> None:
    ctrl = StubController(_default_config(), target_phase=4)
    current_phase = 0
    elapsed = 0.0

    # Stay on phase 0 (t=0..9), switch at t=10 -> yellow t=10..12 -> green 4 at t=13..14
    for t in range(15):
        action = ctrl.select_action(
            _state(sim_time=t, phase=current_phase, elapsed=elapsed)
        )
        if action.should_switch:
            current_phase = action.target_phase
            elapsed = 0.0
        else:
            elapsed += 1.0

    snap = ctrl.get_metrics_snapshot()
    assert set(snap.keys()) == {
        "phase_switches",
        "avg_green_duration_s",
        "avg_green_duration_by_phase",
        "total_green_time_by_phase",
        "starvation_guard_triggers",
    }
    assert snap["phase_switches"] == 1
    assert snap["total_green_time_by_phase"] == {0: 10.0, 2: 0.0, 4: 2.0, 6: 0.0}
    assert snap["avg_green_duration_by_phase"] == {0: 10.0, 2: 0.0, 4: 2.0, 6: 0.0}
    assert snap["avg_green_duration_s"] == 6.0
    assert snap["starvation_guard_triggers"] == 0

    ctrl.reset()
    assert ctrl.reset_calls == 2
    assert ctrl._signal_state == SignalState.GREEN
    reset_snap = ctrl.get_metrics_snapshot()
    assert reset_snap["phase_switches"] == 0
    assert reset_snap["avg_green_duration_s"] == 0.0
    assert reset_snap["total_green_time_by_phase"] == {0: 0.0, 2: 0.0, 4: 0.0, 6: 0.0}


def test_invalid_subclass_phase_raises_value_error() -> None:
    ctrl = StubController(_default_config(), target_phase=99)
    with pytest.raises(ValueError, match="invalid phase 99"):
        ctrl.select_action(_state(sim_time=10, phase=0, elapsed=10))


def test_subsecond_step_length_respects_yellow_duration() -> None:
    ctrl = StubController(_default_config(), target_phase=4)
    # Trigger switch at elapsed == min_green with step_length == 0.5s
    a0 = ctrl.select_action(
        _state(sim_time=10.0, phase=0, elapsed=10.0, step_length=0.5)
    )
    assert a0.target_phase == 1

    # Needs 6 steps of 0.5s to reach 3.0s yellow clearance
    results = []
    for i in range(1, 7):
        a = ctrl.select_action(
            _state(sim_time=10.0 + i * 0.5, phase=1, elapsed=i * 0.5, step_length=0.5)
        )
        results.append(a.target_phase)

    assert results == [1, 1, 1, 1, 1, 4]


def test_tung_w103_per_phase_all_red_map_and_real_lanes() -> None:
    cfg = {
        "controller": {
            "tls_id": "J0",
            "safety": {
                "min_green": 10.0,
                "max_green": 30.0,
                "yellow_time": 3.0,
                "all_red_time": 1.0,
            },
        }
    }
    ctrl = StubController(cfg, target_phase=2)
    assert ctrl.all_red_map == DEFAULT_ALL_RED_MAP
    assert ctrl.incoming_lanes == DEFAULT_INCOMING_LANES

    # Phase 0 -> yellow 1 (3s) -> all-red 8 (1s) -> phase 2
    seq = []
    a = ctrl.select_action(_state(sim_time=10, phase=0, elapsed=10))
    seq.append((a.target_phase, a.reason))
    cur = a.target_phase
    for t in range(11, 15):
        a = ctrl.select_action(_state(sim_time=t, phase=cur, elapsed=0))
        seq.append((a.target_phase, a.reason))
        cur = a.target_phase
    assert seq == [
        (1, "controller_switch"),
        (1, "yellow_clearance"),
        (1, "yellow_clearance"),
        (8, "all_red_clearance"),
        (2, "transition_to_green"),
    ]

    # Phase 2 -> yellow 3 (3s) -> all-red 9 (1s) -> phase 4
    ctrl.desired_phase = 4
    seq2 = []
    a = ctrl.select_action(_state(sim_time=25, phase=2, elapsed=10))
    seq2.append((a.target_phase, a.reason))
    cur = a.target_phase
    for t in range(26, 30):
        a = ctrl.select_action(_state(sim_time=t, phase=cur, elapsed=0))
        seq2.append((a.target_phase, a.reason))
        cur = a.target_phase
    assert seq2 == [
        (3, "controller_switch"),
        (3, "yellow_clearance"),
        (3, "yellow_clearance"),
        (9, "all_red_clearance"),
        (4, "transition_to_green"),
    ]

    q_state = _state(
        sim_time=30,
        phase=4,
        elapsed=1,
        lane_queues={
            "N2J_0": 2,
            "N2J_1": 3,
            "S2J_0": 1,
            "S2J_1": 4,
            "N2J_2": 5,
            "S2J_2": 2,
        },
    )
    assert ctrl.get_phase_queue(q_state, 0) == 10
    assert ctrl.get_phase_queue(q_state, 2) == 7


def test_loc_pr2_yaml_schema_compatibility() -> None:
    # Exact schema from branch levantranloc (PR #2): config/controller_config.yaml
    loc_yaml = {
        "controller": {"default": "fixed_time"},
        "fixed_time": {
            "cycle_length": 90,
            "green_min": 10,
            "green_max": 45,
            "yellow": 3,
            "all_red": 1,
        },
        "adaptive": {
            "green_min": 10,
            "green_max": 50,
            "yellow": 3,
            "all_red": 1,
            "queue_threshold": 5,
        },
    }

    fixed = StubController(loc_yaml)
    assert fixed.controller_mode == "fixed_time"
    assert fixed.min_green == 10.0
    assert fixed.max_green == 45.0
    assert fixed.yellow_time == 3.0
    assert fixed.all_red_time == 1.0
    assert fixed.all_red_map == {0: 8, 2: 9, 4: 10, 6: 11}
    assert fixed.incoming_lanes == DEFAULT_INCOMING_LANES

    adaptive = StubController(loc_yaml, controller_mode="adaptive")
    assert adaptive.controller_mode == "adaptive"
    assert adaptive.min_green == 10.0
    assert adaptive.max_green == 50.0
    assert adaptive.mode_config["queue_threshold"] == 5


def test_all_red_map_validation_and_initial_all_red_sync() -> None:
    with pytest.raises(ValueError, match="missing"):
        StubController(
            _default_config(
                safety={"all_red_time": 1.0},
                phases={"all_red_map": {0: 8, 2: 9, 4: 10}},
            )
        )

    with pytest.raises(ValueError, match="collide"):
        StubController(
            _default_config(
                safety={"all_red_time": 1.0},
                phases={"all_red_map": {0: 8, 2: 9, 4: 10, 6: 1}},
            )
        )

    ctrl = StubController(_default_config(safety={"all_red_time": 1.0}))
    action = ctrl.select_action(_state(sim_time=0, phase=8, elapsed=0))
    assert action.target_phase == 2
    assert action.should_switch is True
    assert action.reason == "transition_to_green"
