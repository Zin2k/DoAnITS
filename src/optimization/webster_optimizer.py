"""Static and dynamic rolling-window Webster signal timing optimizer (W2-04).

Reference specification:
- docs/architecture/algorithm_design_and_controller_contract.md (§3.2)
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from src.controllers.base_controller import (
    DEFAULT_GREEN_PHASES,
    DEFAULT_INCOMING_LANES,
    DEFAULT_PHASE_DIRECTIONS,
    TrafficState,
)


@dataclass
class WebsterConfig:
    """Hyperparameters and safety clamps for the Webster optimizer."""

    saturation_flow_veh_per_s: float = 0.50
    lost_time_per_phase_s: float = 4.0
    min_cycle_s: float = 40.0
    max_cycle_s: float = 120.0
    max_flow_ratio_cap: float = 0.85
    rolling_window_s: float = 120.0
    ema_alpha: float = 0.30
    min_flow_epsilon: float = 1e-4
    min_green: float = 10.0
    max_green: float = 50.0
    step_length: float = 1.0

    def __post_init__(self) -> None:
        if self.saturation_flow_veh_per_s <= 0:
            raise ValueError(
                "saturation_flow_veh_per_s must be > 0, "
                f"got {self.saturation_flow_veh_per_s}"
            )
        if self.lost_time_per_phase_s < 0:
            raise ValueError(
                f"lost_time_per_phase_s must be >= 0, got {self.lost_time_per_phase_s}"
            )
        if self.min_cycle_s <= 0 or self.max_cycle_s < self.min_cycle_s:
            raise ValueError(
                f"Invalid cycle bounds: [{self.min_cycle_s}, {self.max_cycle_s}]"
            )
        if not (0.0 < self.max_flow_ratio_cap < 1.0):
            raise ValueError(
                "max_flow_ratio_cap must lie in (0, 1), "
                f"got {self.max_flow_ratio_cap}"
            )
        if self.rolling_window_s <= 0:
            raise ValueError(
                f"rolling_window_s must be > 0, got {self.rolling_window_s}"
            )
        if not (0.0 < self.ema_alpha <= 1.0):
            raise ValueError(f"ema_alpha must lie in (0, 1], got {self.ema_alpha}")
        if self.min_green <= 0 or self.max_green < self.min_green:
            raise ValueError(
                f"Invalid green bounds: [{self.min_green}, {self.max_green}]"
            )
        if self.step_length <= 0:
            raise ValueError(f"step_length must be > 0, got {self.step_length}")

    @classmethod
    def from_mapping(
        cls,
        raw: Mapping[str, Any] | None = None,
        *,
        min_green: float = 10.0,
        max_green: float = 50.0,
        lost_time_per_phase_s: float = 4.0,
    ) -> WebsterConfig:
        """Create a validated WebsterConfig from a YAML dictionary."""
        data = dict(raw) if raw else {}
        return cls(
            saturation_flow_veh_per_s=float(
                data.get("saturation_flow_veh_per_s", 0.50)
            ),
            lost_time_per_phase_s=float(
                data.get("lost_time_per_phase_s", lost_time_per_phase_s)
            ),
            min_cycle_s=float(data.get("min_cycle_s", 40.0)),
            max_cycle_s=float(data.get("max_cycle_s", 120.0)),
            max_flow_ratio_cap=float(data.get("max_flow_ratio_cap", 0.85)),
            rolling_window_s=float(data.get("rolling_window_s", 120.0)),
            ema_alpha=float(data.get("ema_alpha", 0.30)),
            min_flow_epsilon=float(data.get("min_flow_epsilon", 1e-4)),
            min_green=float(data.get("min_green", min_green)),
            max_green=float(data.get("max_green", max_green)),
            step_length=float(data.get("step_length", 1.0)),
        )


@dataclass(frozen=True)
class WebsterAllocation:
    """Result of one Webster cycle and green-split computation."""

    cycle_length_s: float
    green_durations: dict[int, float]
    flow_ratios: dict[int, float]
    total_flow_ratio: float
    saturated: bool


class WebsterOptimizer:
    """Dynamic Webster optimizer with rolling-window flow estimation and EMA smoothing.

    Uses exact per-lane ``lane_arrivals`` when provided by ``StateExtractor`` (W2-03),
    and falls back cleanly to estimating arrivals from ``lane_vehicle_counts`` and
    standing ``lane_queues`` (or ``queue_by_direction``) when ``lane_arrivals`` is absent.
    """

    def __init__(
        self,
        green_phases: Sequence[int] = DEFAULT_GREEN_PHASES,
        incoming_lanes: Mapping[int, Sequence[str]] | None = None,
        phase_directions: Mapping[int, Sequence[str]] | None = None,
        config: WebsterConfig | None = None,
    ) -> None:
        self.green_phases: tuple[int, ...] = tuple(int(p) for p in green_phases)
        if not self.green_phases:
            raise ValueError("green_phases must not be empty.")

        if incoming_lanes is not None:
            self.incoming_lanes: dict[int, tuple[str, ...]] = {
                p: tuple(incoming_lanes.get(p, ())) for p in self.green_phases
            }
        elif self.green_phases == DEFAULT_GREEN_PHASES:
            self.incoming_lanes = dict(DEFAULT_INCOMING_LANES)
        else:
            self.incoming_lanes = {p: () for p in self.green_phases}

        if phase_directions is not None:
            self.phase_directions: dict[int, tuple[str, ...]] = {
                p: tuple(phase_directions.get(p, ())) for p in self.green_phases
            }
        elif self.green_phases == DEFAULT_GREEN_PHASES:
            self.phase_directions = dict(DEFAULT_PHASE_DIRECTIONS)
        else:
            self.phase_directions = {p: () for p in self.green_phases}

        self.config: WebsterConfig = config or WebsterConfig()

        self._window: deque[tuple[float, float, dict[str, float]]] = deque()
        self._prev_lane_counts: dict[str, int] = {}
        self._latest_queues: dict[str, float] = {}
        self._ema_flows: dict[str, float] = {}
        self._last_allocation: WebsterAllocation | None = None
        self.reset()

    def reset(self) -> None:
        """Clear observation buffers, EMA state, and cached allocations."""
        self._window.clear()
        self._prev_lane_counts.clear()
        self._latest_queues.clear()
        self._ema_flows.clear()
        self._last_allocation = None

    def observe(self, state: TrafficState) -> None:
        """Record one simulation step into the rolling arrival window."""
        dt = state.step_length
        arrivals: dict[str, float] = {}

        all_lanes = {lane for lanes in self.incoming_lanes.values() for lane in lanes}

        if state.lane_arrivals:
            for lane in all_lanes:
                arrivals[lane] = float(max(0, state.lane_arrivals.get(lane, 0)))
                self._latest_queues[lane] = float(
                    max(0, state.lane_queues.get(lane, 0))
                )
        elif state.lane_vehicle_counts or state.lane_queues:
            for lane in all_lanes:
                curr_cnt = max(0, state.lane_vehicle_counts.get(lane, 0))
                prev_cnt = self._prev_lane_counts.get(lane)
                delta = (
                    max(0, curr_cnt - prev_cnt) if prev_cnt is not None else curr_cnt
                )
                self._prev_lane_counts[lane] = curr_cnt
                arrivals[lane] = float(delta)
                self._latest_queues[lane] = float(
                    max(0, state.lane_queues.get(lane, 0))
                )
        elif state.queue_by_direction or state.vehicle_count_by_direction:
            all_dirs = {d for dirs in self.phase_directions.values() for d in dirs}
            for direction in all_dirs:
                key = f"dir:{direction}"
                curr_cnt = max(
                    0,
                    state.vehicle_count_by_direction.get(
                        direction, state.queue_by_direction.get(direction, 0)
                    ),
                )
                prev_cnt = self._prev_lane_counts.get(key)
                delta = (
                    max(0, curr_cnt - prev_cnt) if prev_cnt is not None else curr_cnt
                )
                self._prev_lane_counts[key] = curr_cnt
                arrivals[key] = float(delta)
                self._latest_queues[key] = float(
                    max(0, state.queue_by_direction.get(direction, 0))
                )

        self._window.append((state.sim_time, dt, arrivals))

        cutoff = state.sim_time - self.config.rolling_window_s
        while len(self._window) > 1 and self._window[0][0] < cutoff:
            self._window.popleft()

    def estimate_phase_flows(self) -> dict[int, float]:
        """Estimate critical arrival flow rate (veh/s) for each green phase via EMA."""
        if not self._window:
            return {p: 0.0 for p in self.green_phases}

        observed_duration = sum(dt for _, dt, _ in self._window)
        if observed_duration <= 0:
            return {p: 0.0 for p in self.green_phases}

        totals: dict[str, float] = {}
        for _, _, step_arrivals in self._window:
            for key, count in step_arrivals.items():
                totals[key] = totals.get(key, 0.0) + count

        alpha = self.config.ema_alpha
        queue_horizon = max(observed_duration, 30.0)
        for key in set(totals) | set(self._latest_queues):
            win_rate = totals.get(key, 0.0) / observed_duration
            queue_floor = self._latest_queues.get(key, 0.0) / queue_horizon
            measured = max(win_rate, queue_floor)
            if key not in self._ema_flows:
                self._ema_flows[key] = measured
            else:
                self._ema_flows[key] = (
                    alpha * measured + (1.0 - alpha) * self._ema_flows[key]
                )

        phase_flows: dict[int, float] = {}
        for phase in self.green_phases:
            lanes = self.incoming_lanes.get(phase, ())
            lane_vals = [
                self._ema_flows[lane] for lane in lanes if lane in self._ema_flows
            ]
            if lane_vals:
                phase_flows[phase] = max(lane_vals)
                continue
            dirs = self.phase_directions.get(phase, ())
            dir_vals = [
                self._ema_flows[f"dir:{d}"]
                for d in dirs
                if f"dir:{d}" in self._ema_flows
            ]
            phase_flows[phase] = max(dir_vals) if dir_vals else 0.0
        return phase_flows

    def compute_allocation(
        self, flow_rates_by_phase: Mapping[int, float] | None = None
    ) -> WebsterAllocation:
        """Compute optimal cycle length and per-phase green splits using Webster's formula."""
        cfg = self.config
        flows = (
            {
                p: max(0.0, float(flow_rates_by_phase.get(p, 0.0)))
                for p in self.green_phases
            }
            if flow_rates_by_phase is not None
            else self.estimate_phase_flows()
        )

        flow_ratios = {
            p: flows[p] / cfg.saturation_flow_veh_per_s for p in self.green_phases
        }
        total_y = sum(flow_ratios.values())
        total_lost_time = len(self.green_phases) * cfg.lost_time_per_phase_s

        # Edge Case 1: Zero / very low traffic -> avoid division by zero, use min_green
        if total_y <= cfg.min_flow_epsilon:
            greens = {p: cfg.min_green for p in self.green_phases}
            alloc = WebsterAllocation(
                cycle_length_s=round(sum(greens.values()) + total_lost_time, 4),
                green_durations=greens,
                flow_ratios={p: round(flow_ratios[p], 6) for p in self.green_phases},
                total_flow_ratio=round(total_y, 6),
                saturated=False,
            )
            self._last_allocation = alloc
            return alloc

        # Edge Case 2: Oversaturated traffic -> cap Y and clamp C0 to [min_cycle, max_cycle]
        saturated = total_y >= cfg.max_flow_ratio_cap
        y_eff = min(total_y, cfg.max_flow_ratio_cap)
        raw_cycle = (1.5 * total_lost_time + 5.0) / (1.0 - y_eff)
        min_feasible_cycle = max(
            cfg.min_cycle_s, total_lost_time + len(self.green_phases) * cfg.min_green
        )
        max_feasible_cycle = max(min_feasible_cycle, cfg.max_cycle_s)
        clamped_cycle = min(max(raw_cycle, min_feasible_cycle), max_feasible_cycle)

        effective_green_budget = max(0.0, clamped_cycle - total_lost_time)
        greens: dict[int, float] = {}
        for phase in self.green_phases:
            raw_g = (flow_ratios[phase] / total_y) * effective_green_budget
            clipped = min(max(raw_g, cfg.min_green), cfg.max_green)
            stepped = round(clipped / cfg.step_length) * cfg.step_length
            greens[phase] = round(min(max(stepped, cfg.min_green), cfg.max_green), 4)

        alloc = WebsterAllocation(
            cycle_length_s=round(sum(greens.values()) + total_lost_time, 4),
            green_durations=greens,
            flow_ratios={p: round(flow_ratios[p], 6) for p in self.green_phases},
            total_flow_ratio=round(total_y, 6),
            saturated=saturated,
        )
        self._last_allocation = alloc
        return alloc

    @property
    def last_allocation(self) -> WebsterAllocation | None:
        """Return the most recently computed Webster allocation, if any."""
        return self._last_allocation
