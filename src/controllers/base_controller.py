"""Abstract base controller, data contracts, and safety FSM for traffic signals (W1-04).

This module deliberately has zero imports from ``traci`` or ``libsumo`` so that
all signal controllers and optimization routines can be unit-tested offline and
run identically on either TraCI (GUI) or Libsumo (headless benchmarks).

Reference specifications:
- docs/architecture/algorithm_design_and_controller_contract.md (W1-04)
- docs/architecture/architecture.md (W1-01)
- docs/architecture/vision_and_kpi_schema.md (W1-05)
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping

DEFAULT_GREEN_PHASES: tuple[int, ...] = (0, 2, 4, 6)
DEFAULT_YELLOW_MAP: dict[int, int] = {0: 1, 2: 3, 4: 5, 6: 7}
# Verified against feat/sumo-network (W1-03): sumo_env/network/intersection.tll.xml & .edg.xml
DEFAULT_ALL_RED_MAP: dict[int, int] = {0: 8, 2: 9, 4: 10, 6: 11}
DEFAULT_INCOMING_LANES: dict[int, tuple[str, ...]] = {
    0: ("N2J_0", "N2J_1", "S2J_0", "S2J_1"),
    2: ("N2J_2", "S2J_2"),
    4: ("E2J_0", "E2J_1", "W2J_0", "W2J_1"),
    6: ("E2J_2", "W2J_2"),
}
DEFAULT_OUTGOING_LANES: dict[int, tuple[str, ...]] = {
    0: ("J2W_0", "J2S_0", "J2S_1", "J2E_0", "J2N_0", "J2N_1"),
    2: ("J2E_2", "J2W_2"),
    4: ("J2N_0", "J2W_0", "J2W_1", "J2S_0", "J2E_0", "J2E_1"),
    6: ("J2S_2", "J2N_2"),
}
DEFAULT_PHASE_DIRECTIONS: dict[int, tuple[str, ...]] = {
    0: ("N", "S"),
    2: ("N", "S"),
    4: ("E", "W"),
    6: ("E", "W"),
}


class SignalState(str, Enum):
    """Internal safety finite-state-machine state of a traffic signal controller."""

    GREEN = "green"
    YELLOW = "yellow"
    ALL_RED = "all_red"


@dataclass
class TrafficState:
    """Normalized intersection snapshot passed from StateExtractor to a controller.

    Supports both per-lane measurements (recommended for 4-phase left-turn control)
    and aggregated per-direction fallback dictionaries matching ``architecture.md``.
    """

    sim_time: float
    current_phase: int
    elapsed_phase_time: float
    step_length: float = 1.0
    lane_queues: dict[str, int] = field(default_factory=dict)
    lane_vehicle_counts: dict[str, int] = field(default_factory=dict)
    lane_waiting_times: dict[str, float] = field(default_factory=dict)
    lane_mean_speeds: dict[str, float] = field(default_factory=dict)
    lane_occupancies: dict[str, float] = field(default_factory=dict)
    lane_arrivals: dict[str, int] = field(default_factory=dict)
    outgoing_lane_queues: dict[str, int] = field(default_factory=dict)
    queue_by_direction: dict[str, int] = field(default_factory=dict)
    vehicle_count_by_direction: dict[str, int] = field(default_factory=dict)
    waiting_time_by_direction: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.sim_time < 0:
            raise ValueError(f"sim_time must be >= 0, got {self.sim_time}")
        if self.elapsed_phase_time < 0:
            raise ValueError(
                f"elapsed_phase_time must be >= 0, got {self.elapsed_phase_time}"
            )
        if self.step_length <= 0:
            raise ValueError(f"step_length must be > 0, got {self.step_length}")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TrafficState:
        """Build a TrafficState from a dictionary.

        Accepts either ``elapsed_phase_time`` (W1-04 contract) or ``phase_elapsed``
        (W1-01 ``architecture.md`` section 5.3).
        """
        if "sim_time" not in data:
            raise KeyError("TrafficState dictionary missing required key: 'sim_time'")
        if "current_phase" not in data:
            raise KeyError(
                "TrafficState dictionary missing required key: 'current_phase'"
            )

        if "elapsed_phase_time" in data:
            elapsed = float(data["elapsed_phase_time"])
        elif "phase_elapsed" in data:
            elapsed = float(data["phase_elapsed"])
        else:
            raise KeyError(
                "TrafficState dictionary missing required key: "
                "'elapsed_phase_time' (or 'phase_elapsed')"
            )

        return cls(
            sim_time=float(data["sim_time"]),
            current_phase=int(data["current_phase"]),
            elapsed_phase_time=elapsed,
            step_length=float(data.get("step_length", 1.0)),
            lane_queues={
                str(k): int(v) for k, v in data.get("lane_queues", {}).items()
            },
            lane_vehicle_counts={
                str(k): int(v) for k, v in data.get("lane_vehicle_counts", {}).items()
            },
            lane_waiting_times={
                str(k): float(v) for k, v in data.get("lane_waiting_times", {}).items()
            },
            lane_mean_speeds={
                str(k): float(v) for k, v in data.get("lane_mean_speeds", {}).items()
            },
            lane_occupancies={
                str(k): float(v) for k, v in data.get("lane_occupancies", {}).items()
            },
            lane_arrivals={
                str(k): int(v) for k, v in data.get("lane_arrivals", {}).items()
            },
            outgoing_lane_queues={
                str(k): int(v) for k, v in data.get("outgoing_lane_queues", {}).items()
            },
            queue_by_direction={
                str(k): int(v) for k, v in data.get("queue_by_direction", {}).items()
            },
            vehicle_count_by_direction={
                str(k): int(v)
                for k, v in data.get("vehicle_count_by_direction", {}).items()
            },
            waiting_time_by_direction={
                str(k): float(v)
                for k, v in data.get("waiting_time_by_direction", {}).items()
            },
        )


@dataclass
class ControlAction:
    """Decision returned by a controller on every simulation step."""

    target_phase: int
    should_switch: bool
    phase_duration_hint: float | None = None
    reason: str = "keep_green"
    debug_info: dict[str, float] = field(default_factory=dict)

    def to_legacy_dict(self) -> dict[str, Any]:
        """Convert to the dictionary format specified in ``architecture.md`` §5.4."""
        return {
            "action": "SWITCH" if self.should_switch else "KEEP",
            "next_phase": self.target_phase,
            "green_duration": self.phase_duration_hint,
            "reason": self.reason,
            "debug_info": dict(self.debug_info),
        }


def _normalize_int_map(raw: Mapping[Any, Any] | None) -> dict[int, int]:
    if not raw:
        return {}
    return {int(k): int(v) for k, v in raw.items()}


def _normalize_phase_str_map(
    raw: Mapping[Any, Any] | None, green_phases: tuple[int, ...]
) -> dict[int, tuple[str, ...]]:
    normalized: dict[int, tuple[str, ...]] = {p: () for p in green_phases}
    if not raw:
        return normalized
    for key, values in raw.items():
        phase_id = int(key)
        normalized[phase_id] = tuple(str(item) for item in values)
    return normalized


class BaseController(ABC):
    """Abstract traffic signal controller implementing a centralized safety FSM.

    Subclasses only need to implement :meth:`_decide_next_green_phase`. All green
    duration bounds, mandatory yellow/all-red clearances, starvation guards, and
    standardized controller metrics snapshots are enforced by this base class
    (Template Method pattern).
    """

    CONFIG_SECTION: str | None = None

    def __init__(
        self,
        config: Mapping[str, Any],
        controller_mode: str | None = None,
    ) -> None:
        raw_cfg = dict(config)
        ctrl_cfg = (
            dict(raw_cfg["controller"])
            if isinstance(raw_cfg.get("controller"), Mapping)
            else dict(raw_cfg)
        )
        self.raw_config: dict[str, Any] = raw_cfg
        self.config: dict[str, Any] = ctrl_cfg
        self.tls_id: str = str(ctrl_cfg.get("tls_id", "J0"))

        raw_mode = (
            controller_mode
            or self.CONFIG_SECTION
            or ctrl_cfg.get("type")
            or ctrl_cfg.get("default")
        )
        self.controller_mode: str | None = (
            str(raw_mode) if raw_mode is not None else None
        )

        # Resolve mode-specific section from either top-level (Loc PR #2)
        # or nested inside "controller" (W1-04 proposal).
        if self.controller_mode and isinstance(
            raw_cfg.get(self.controller_mode), Mapping
        ):
            mode_cfg = dict(raw_cfg[self.controller_mode])
        elif self.controller_mode and isinstance(
            ctrl_cfg.get(self.controller_mode), Mapping
        ):
            mode_cfg = dict(ctrl_cfg[self.controller_mode])
        else:
            mode_cfg = {}
        self.mode_config: dict[str, Any] = mode_cfg

        safety_cfg = ctrl_cfg.get("safety") or {}
        phases_cfg = ctrl_cfg.get("phases") or {}

        # Phase configuration & compatibility flag
        raw_green = phases_cfg.get("green_phases", DEFAULT_GREEN_PHASES)
        green_phases = tuple(int(p) for p in raw_green)
        if not green_phases:
            raise ValueError("phases.green_phases must contain at least one phase.")
        if len(set(green_phases)) != len(green_phases):
            raise ValueError(f"phases.green_phases contains duplicates: {green_phases}")
        self.green_phases: tuple[int, ...] = green_phases

        if "manage_yellow_internally" in phases_cfg:
            self.manage_yellow_internally = bool(phases_cfg["manage_yellow_internally"])
        else:
            self.manage_yellow_internally = bool(
                safety_cfg.get("manage_yellow_internally", True)
            )

        def _pick_safety(primary: str, alias: str, default: float) -> float:
            if primary in safety_cfg:
                return float(safety_cfg[primary])
            if alias in mode_cfg:
                return float(mode_cfg[alias])
            return default

        # Safety bounds (supports both W1-04 safety.* keys and Loc PR #2 aliases)
        self.min_green: float = _pick_safety("min_green", "green_min", 10.0)
        self.max_green: float = _pick_safety("max_green", "green_max", 60.0)
        self.yellow_time: float = _pick_safety("yellow_time", "yellow", 3.0)
        self.all_red_time: float = _pick_safety("all_red_time", "all_red", 0.0)
        self.max_wait_without_green: float = _pick_safety(
            "max_wait_without_green", "max_wait_without_green", 120.0
        )

        if self.min_green <= 0:
            raise ValueError(f"safety.min_green must be > 0, got {self.min_green}")
        if self.max_green < self.min_green:
            raise ValueError(
                f"safety.max_green ({self.max_green}) must be >= "
                f"safety.min_green ({self.min_green})"
            )
        if self.yellow_time < 0:
            raise ValueError(f"safety.yellow_time must be >= 0, got {self.yellow_time}")
        if self.manage_yellow_internally and self.yellow_time <= 0:
            raise ValueError(
                "safety.yellow_time must be > 0 when manage_yellow_internally=True."
            )
        if self.all_red_time < 0:
            raise ValueError(
                f"safety.all_red_time must be >= 0, got {self.all_red_time}"
            )
        if self.max_wait_without_green <= 0:
            raise ValueError(
                "safety.max_wait_without_green must be > 0, "
                f"got {self.max_wait_without_green}"
            )

        # Yellow & all-red phase mapping
        raw_yellow_map = phases_cfg.get("yellow_map")
        if (
            raw_yellow_map is None
            and self.manage_yellow_internally
            and self.green_phases == DEFAULT_GREEN_PHASES
        ):
            self.yellow_map: dict[int, int] = dict(DEFAULT_YELLOW_MAP)
        else:
            self.yellow_map = _normalize_int_map(raw_yellow_map)

        raw_all_red = phases_cfg.get("all_red_phase")
        raw_all_red_map = phases_cfg.get("all_red_map")
        self.all_red_phase: int | None = (
            int(raw_all_red) if raw_all_red is not None else None
        )
        if raw_all_red_map is not None:
            self.all_red_map: dict[int, int] = _normalize_int_map(raw_all_red_map)
        elif raw_all_red is not None:
            self.all_red_map = {p: int(raw_all_red) for p in self.green_phases}
        elif (
            self.manage_yellow_internally
            and self.all_red_time > 0
            and self.green_phases == DEFAULT_GREEN_PHASES
        ):
            self.all_red_map = dict(DEFAULT_ALL_RED_MAP)
        else:
            self.all_red_map = {}

        if self.manage_yellow_internally:
            missing_yellow = [p for p in self.green_phases if p not in self.yellow_map]
            if missing_yellow:
                raise ValueError(
                    f"Missing yellow_map entries for green phases: {missing_yellow}"
                )
            yellow_ids = set(self.yellow_map.values())
            overlap = yellow_ids.intersection(self.green_phases)
            if overlap:
                raise ValueError(
                    f"yellow_map values collide with green_phases: {sorted(overlap)}"
                )
            if self.all_red_time > 0:
                missing_all_red = [
                    p for p in self.green_phases if p not in self.all_red_map
                ]
                if missing_all_red:
                    raise ValueError(
                        "phases.all_red_phase or phases.all_red_map must cover all "
                        f"green phases when safety.all_red_time > 0; missing: "
                        f"{missing_all_red}"
                    )
                all_red_ids = set(self.all_red_map.values())
                ar_overlap = all_red_ids.intersection(self.green_phases) | (
                    all_red_ids.intersection(yellow_ids)
                )
                if ar_overlap:
                    raise ValueError(
                        f"all_red_map / all_red_phase values ({sorted(ar_overlap)}) "
                        "collide with green or yellow phases."
                    )

        self._yellow_to_green: dict[int, int] = {
            y: g for g, y in self.yellow_map.items() if g in self.green_phases
        }
        all_red_values = [
            self.all_red_map[p] for p in self.green_phases if p in self.all_red_map
        ]
        if all_red_values and len(set(all_red_values)) == len(all_red_values):
            self._all_red_to_green: dict[int, int] = {
                ar: g for g, ar in self.all_red_map.items() if g in self.green_phases
            }
        elif all_red_values:
            self._all_red_to_green = {all_red_values[0]: self.green_phases[0]}
        else:
            self._all_red_to_green = {}

        # Lane & direction mappings (use verified W1-03 defaults when omitted)
        raw_in_lanes = phases_cfg.get("incoming_lanes")
        if raw_in_lanes is None and self.green_phases == DEFAULT_GREEN_PHASES:
            self.incoming_lanes: dict[int, tuple[str, ...]] = dict(
                DEFAULT_INCOMING_LANES
            )
        else:
            self.incoming_lanes = _normalize_phase_str_map(
                raw_in_lanes, self.green_phases
            )

        raw_out_lanes = phases_cfg.get("outgoing_lanes")
        if raw_out_lanes is None and self.green_phases == DEFAULT_GREEN_PHASES:
            self.outgoing_lanes: dict[int, tuple[str, ...]] = dict(
                DEFAULT_OUTGOING_LANES
            )
        else:
            self.outgoing_lanes = _normalize_phase_str_map(
                raw_out_lanes, self.green_phases
            )

        raw_dirs = phases_cfg.get("phase_directions")
        if raw_dirs is None and self.green_phases == DEFAULT_GREEN_PHASES:
            self.phase_directions: dict[int, tuple[str, ...]] = dict(
                DEFAULT_PHASE_DIRECTIONS
            )
        else:
            self.phase_directions = _normalize_phase_str_map(
                raw_dirs, self.green_phases
            )

        # Internal FSM & metrics attributes initialized in reset()
        self._initialized: bool = False
        self._signal_state: SignalState = SignalState.GREEN
        self._active_green_phase: int = self.green_phases[0]
        self._pending_green_phase: int | None = None
        self._transition_elapsed: float = 0.0
        self._time_since_last_green: dict[int, float] = {}
        self._total_green_time_by_phase: dict[int, float] = {}
        self._green_visits_by_phase: dict[int, int] = {}
        self._phase_switches: int = 0
        self._starvation_guard_triggers: int = 0
        self._last_decision_reason: str = "keep_green"
        self._last_debug_info: dict[str, float] = {}

        self.reset()

    def reset(self) -> None:
        """Reset all internal FSM timers, phase tracking, and metric counters."""
        self._initialized = False
        self._signal_state = SignalState.GREEN
        self._active_green_phase = self.green_phases[0]
        self._pending_green_phase = None
        self._transition_elapsed = 0.0
        self._time_since_last_green = {p: 0.0 for p in self.green_phases}
        self._total_green_time_by_phase = {p: 0.0 for p in self.green_phases}
        self._green_visits_by_phase = {p: 0 for p in self.green_phases}
        self._phase_switches = 0
        self._starvation_guard_triggers = 0
        self._last_decision_reason = "keep_green"
        self._last_debug_info = {}
        self._on_reset()

    def _on_reset(self) -> None:
        """Optional hook for subclasses to clear algorithm-specific state on reset."""

    @abstractmethod
    def _decide_next_green_phase(self, state: TrafficState) -> int:
        """Return the desired green phase index (current phase to keep, or another)."""

    def _set_decision_context(
        self, reason: str, debug_info: Mapping[str, float] | None = None
    ) -> None:
        """Allow subclasses to attach a reason string and debug metrics to an action."""
        self._last_decision_reason = reason
        self._last_debug_info = dict(debug_info) if debug_info else {}

    def get_green_duration_hint(self, phase: int) -> float | None:
        """Return suggested duration (seconds) for ``phase``; subclasses may override."""
        return self.max_green

    def get_next_cyclic_phase(self, current_green: int) -> int:
        """Return the next green phase in configured round-robin order."""
        idx = self.green_phases.index(current_green)
        return self.green_phases[(idx + 1) % len(self.green_phases)]

    def get_phase_queue(self, state: TrafficState, phase: int) -> int:
        """Total halting vehicles for ``phase`` (per-lane first, direction fallback)."""
        lanes = self.incoming_lanes.get(phase, ())
        if lanes and state.lane_queues:
            return sum(state.lane_queues.get(lane, 0) for lane in lanes)
        directions = self.phase_directions.get(phase, ())
        if directions and state.queue_by_direction:
            return sum(state.queue_by_direction.get(d, 0) for d in directions)
        return 0

    def get_phase_vehicle_count(self, state: TrafficState, phase: int) -> int:
        """Total vehicles on incoming approaches for ``phase``."""
        lanes = self.incoming_lanes.get(phase, ())
        if lanes and state.lane_vehicle_counts:
            return sum(state.lane_vehicle_counts.get(lane, 0) for lane in lanes)
        directions = self.phase_directions.get(phase, ())
        if directions and state.vehicle_count_by_direction:
            return sum(state.vehicle_count_by_direction.get(d, 0) for d in directions)
        return 0

    def get_phase_waiting_time(self, state: TrafficState, phase: int) -> float:
        """Accumulated waiting time (seconds) on incoming approaches for ``phase``."""
        lanes = self.incoming_lanes.get(phase, ())
        if lanes and state.lane_waiting_times:
            return sum(state.lane_waiting_times.get(lane, 0.0) for lane in lanes)
        directions = self.phase_directions.get(phase, ())
        if directions and state.waiting_time_by_direction:
            return sum(state.waiting_time_by_direction.get(d, 0.0) for d in directions)
        return 0.0

    def select_action(self, state: TrafficState | Mapping[str, Any]) -> ControlAction:
        """Evaluate safety invariants and return the signal control action for this step."""
        snapshot = (
            state if isinstance(state, TrafficState) else TrafficState.from_dict(state)
        )
        dt = snapshot.step_length

        if not self._initialized:
            self._sync_initial_phase(snapshot.current_phase)

        if self._signal_state == SignalState.YELLOW:
            return self._handle_yellow_state(snapshot, dt)
        if self._signal_state == SignalState.ALL_RED:
            return self._handle_all_red_state(snapshot, dt)
        return self._handle_green_state(snapshot, dt)

    def decide(self, state: TrafficState | Mapping[str, Any]) -> dict[str, Any]:
        """Legacy wrapper matching ``docs/architecture/architecture.md`` §5.4."""
        return self.select_action(state).to_legacy_dict()

    def get_metrics_snapshot(self) -> dict[str, int | float | dict[int, float]]:
        """Return standardized controller metrics matching ``benchmark_summary.csv`` (W1-05)."""
        total_green = sum(self._total_green_time_by_phase.values())
        total_visits = sum(self._green_visits_by_phase.values())
        avg_green_global = (
            round(total_green / total_visits, 4) if total_visits > 0 else 0.0
        )
        avg_green_by_phase = {
            p: (
                round(
                    self._total_green_time_by_phase[p] / self._green_visits_by_phase[p],
                    4,
                )
                if self._green_visits_by_phase[p] > 0
                else 0.0
            )
            for p in self.green_phases
        }
        total_green_by_phase = {
            p: round(self._total_green_time_by_phase[p], 4) for p in self.green_phases
        }
        return {
            "phase_switches": self._phase_switches,
            "avg_green_duration_s": avg_green_global,
            "avg_green_duration_by_phase": avg_green_by_phase,
            "total_green_time_by_phase": total_green_by_phase,
            "starvation_guard_triggers": self._starvation_guard_triggers,
        }

    def _sync_initial_phase(self, initial_phase: int) -> None:
        if initial_phase in self.green_phases:
            self._active_green_phase = initial_phase
            self._signal_state = SignalState.GREEN
            self._green_visits_by_phase[initial_phase] = 1
        elif self.manage_yellow_internally and initial_phase in self._yellow_to_green:
            matching_green = self._yellow_to_green[initial_phase]
            self._active_green_phase = matching_green
            self._pending_green_phase = self.get_next_cyclic_phase(matching_green)
            self._signal_state = SignalState.YELLOW
            self._transition_elapsed = 0.0
        elif self.manage_yellow_internally and initial_phase in self._all_red_to_green:
            matching_green = self._all_red_to_green[initial_phase]
            self._active_green_phase = matching_green
            self._pending_green_phase = self.get_next_cyclic_phase(matching_green)
            self._signal_state = SignalState.ALL_RED
            self._transition_elapsed = 0.0
        else:
            raise ValueError(f"Unknown initial phase: {initial_phase}")
        self._initialized = True

    def _handle_yellow_state(self, state: TrafficState, dt: float) -> ControlAction:
        self._transition_elapsed += dt
        for phase in self.green_phases:
            self._time_since_last_green[phase] += dt

        if self._transition_elapsed < self.yellow_time:
            yellow_phase = self.yellow_map[self._active_green_phase]
            return ControlAction(
                target_phase=yellow_phase,
                should_switch=(yellow_phase != state.current_phase),
                phase_duration_hint=round(
                    self.yellow_time - self._transition_elapsed, 4
                ),
                reason="yellow_clearance",
            )

        if self.all_red_time > 0:
            all_red_phase = self.all_red_map[self._active_green_phase]
            self._signal_state = SignalState.ALL_RED
            self._transition_elapsed = 0.0
            return ControlAction(
                target_phase=all_red_phase,
                should_switch=(all_red_phase != state.current_phase),
                phase_duration_hint=self.all_red_time,
                reason="all_red_clearance",
            )

        return self._enter_pending_green(state, dt)

    def _handle_all_red_state(self, state: TrafficState, dt: float) -> ControlAction:
        self._transition_elapsed += dt
        for phase in self.green_phases:
            self._time_since_last_green[phase] += dt

        if self._transition_elapsed < self.all_red_time:
            all_red_phase = self.all_red_map[self._active_green_phase]
            return ControlAction(
                target_phase=all_red_phase,
                should_switch=(all_red_phase != state.current_phase),
                phase_duration_hint=round(
                    self.all_red_time - self._transition_elapsed, 4
                ),
                reason="all_red_clearance",
            )

        return self._enter_pending_green(state, dt)

    def _enter_pending_green(self, state: TrafficState, dt: float) -> ControlAction:
        next_green = (
            self._pending_green_phase
            if self._pending_green_phase is not None
            else self.get_next_cyclic_phase(self._active_green_phase)
        )
        self._pending_green_phase = None
        self._signal_state = SignalState.GREEN
        self._active_green_phase = next_green
        self._transition_elapsed = 0.0
        self._time_since_last_green[next_green] = 0.0
        self._green_visits_by_phase[next_green] += 1
        self._total_green_time_by_phase[next_green] += dt
        return ControlAction(
            target_phase=next_green,
            should_switch=(next_green != state.current_phase),
            phase_duration_hint=self.get_green_duration_hint(next_green),
            reason="transition_to_green",
        )

    def _handle_green_state(self, state: TrafficState, dt: float) -> ControlAction:
        current_green = self._active_green_phase
        self._time_since_last_green[current_green] = 0.0
        for phase in self.green_phases:
            if phase != current_green:
                self._time_since_last_green[phase] += dt

        if state.elapsed_phase_time < self.min_green:
            self._total_green_time_by_phase[current_green] += dt
            return ControlAction(
                target_phase=current_green,
                should_switch=(current_green != state.current_phase),
                phase_duration_hint=round(self.min_green - state.elapsed_phase_time, 4),
                reason="min_green_lock",
            )

        self._last_decision_reason = ""
        self._last_debug_info = {}

        if len(self.green_phases) > 1:
            starved_phase = self._select_starved_phase(state, current_green)
            if starved_phase is not None:
                self._starvation_guard_triggers += 1
                return self._initiate_switch(
                    state=state,
                    next_green=starved_phase,
                    reason="starvation_guard",
                    debug_info={
                        "waited_s": self._time_since_last_green[starved_phase],
                        "queue": float(self.get_phase_queue(state, starved_phase)),
                    },
                )

            if state.elapsed_phase_time >= self.max_green:
                candidate = self._call_subclass_decision(state)
                if candidate == current_green:
                    candidate = self._select_forced_next_phase(state, current_green)
                return self._initiate_switch(
                    state=state,
                    next_green=candidate,
                    reason="max_green_forced",
                    debug_info=dict(self._last_debug_info),
                )

        target_green = self._call_subclass_decision(state)
        if target_green != current_green:
            return self._initiate_switch(
                state=state,
                next_green=target_green,
                reason=self._last_decision_reason or "controller_switch",
                debug_info=dict(self._last_debug_info),
            )

        self._total_green_time_by_phase[current_green] += dt
        return ControlAction(
            target_phase=current_green,
            should_switch=(current_green != state.current_phase),
            phase_duration_hint=self.get_green_duration_hint(current_green),
            reason=self._last_decision_reason or "keep_green",
            debug_info=dict(self._last_debug_info),
        )

    def _call_subclass_decision(self, state: TrafficState) -> int:
        target = int(self._decide_next_green_phase(state))
        if target not in self.green_phases:
            raise ValueError(
                f"_decide_next_green_phase returned invalid phase {target}; "
                f"expected one of {self.green_phases}"
            )
        return target

    def _select_starved_phase(
        self, state: TrafficState, current_green: int
    ) -> int | None:
        candidates = [
            phase
            for phase in self.green_phases
            if phase != current_green
            and self._time_since_last_green[phase] >= self.max_wait_without_green
            and self.get_phase_queue(state, phase) > 0
        ]
        if not candidates:
            return None
        return max(
            candidates,
            key=lambda p: (
                self._time_since_last_green[p],
                self.get_phase_queue(state, p),
            ),
        )

    def _select_forced_next_phase(self, state: TrafficState, current_green: int) -> int:
        waiting = [
            phase
            for phase in self.green_phases
            if phase != current_green and self.get_phase_queue(state, phase) > 0
        ]
        if waiting:
            return max(
                waiting,
                key=lambda p: (
                    self.get_phase_queue(state, p),
                    self._time_since_last_green[p],
                ),
            )
        return self.get_next_cyclic_phase(current_green)

    def _initiate_switch(
        self,
        state: TrafficState,
        next_green: int,
        reason: str,
        debug_info: dict[str, float] | None = None,
    ) -> ControlAction:
        self._phase_switches += 1
        info = dict(debug_info) if debug_info else {}

        if self.manage_yellow_internally:
            yellow_phase = self.yellow_map[self._active_green_phase]
            self._signal_state = SignalState.YELLOW
            self._pending_green_phase = next_green
            self._transition_elapsed = 0.0
            return ControlAction(
                target_phase=yellow_phase,
                should_switch=(yellow_phase != state.current_phase),
                phase_duration_hint=self.yellow_time,
                reason=reason,
                debug_info=info,
            )

        self._signal_state = SignalState.GREEN
        self._active_green_phase = next_green
        self._time_since_last_green[next_green] = 0.0
        self._green_visits_by_phase[next_green] += 1
        self._total_green_time_by_phase[next_green] += state.step_length
        return ControlAction(
            target_phase=next_green,
            should_switch=(next_green != state.current_phase),
            phase_duration_hint=self.get_green_duration_hint(next_green),
            reason=reason,
            debug_info=info,
        )
