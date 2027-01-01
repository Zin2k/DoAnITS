"""Max-Pressure phase pressure calculator and selector (Varaiya, 2013 — W2-04).

Reference specification:
- docs/architecture/algorithm_design_and_controller_contract.md (§3.3)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from src.controllers.base_controller import (
    DEFAULT_GREEN_PHASES,
    DEFAULT_INCOMING_LANES,
    DEFAULT_OUTGOING_LANES,
    DEFAULT_PHASE_DIRECTIONS,
    TrafficState,
)


@dataclass
class MaxPressureConfig:
    """Hyperparameters for Max-Pressure phase evaluation and switching."""

    downstream_weight: float = 0.50
    switch_threshold: float = 2.0
    waiting_time_weight: float = 0.05
    saturation_flow_veh_per_s: float = 0.50
    clip_negative_pressure: bool = False

    def __post_init__(self) -> None:
        if not (0.0 <= self.downstream_weight <= 1.0):
            raise ValueError(
                f"downstream_weight must lie in [0, 1], got {self.downstream_weight}"
            )
        if self.switch_threshold < 0:
            raise ValueError(
                f"switch_threshold must be >= 0, got {self.switch_threshold}"
            )
        if self.waiting_time_weight < 0:
            raise ValueError(
                f"waiting_time_weight must be >= 0, got {self.waiting_time_weight}"
            )
        if self.saturation_flow_veh_per_s <= 0:
            raise ValueError(
                "saturation_flow_veh_per_s must be > 0, "
                f"got {self.saturation_flow_veh_per_s}"
            )

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any] | None = None) -> MaxPressureConfig:
        """Build a validated MaxPressureConfig from a YAML dictionary."""
        data = dict(raw) if raw else {}
        return cls(
            downstream_weight=float(data.get("downstream_weight", 0.50)),
            switch_threshold=float(data.get("switch_threshold", 2.0)),
            waiting_time_weight=float(data.get("waiting_time_weight", 0.05)),
            saturation_flow_veh_per_s=float(
                data.get("saturation_flow_veh_per_s", 0.50)
            ),
            clip_negative_pressure=bool(data.get("clip_negative_pressure", False)),
        )


@dataclass(frozen=True)
class MaxPressureDecision:
    """Output of a single Max-Pressure phase evaluation step."""

    target_phase: int
    should_switch: bool
    pressures: dict[int, float]
    best_phase: int
    pressure_margin: float


class MaxPressureOptimizer:
    """Evaluate phase pressures and select the highest-pressure phase with hysteresis."""

    def __init__(
        self,
        green_phases: Sequence[int] = DEFAULT_GREEN_PHASES,
        incoming_lanes: Mapping[int, Sequence[str]] | None = None,
        outgoing_lanes: Mapping[int, Sequence[str]] | None = None,
        phase_directions: Mapping[int, Sequence[str]] | None = None,
        config: MaxPressureConfig | None = None,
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

        if outgoing_lanes is not None:
            self.outgoing_lanes: dict[int, tuple[str, ...]] = {
                p: tuple(outgoing_lanes.get(p, ())) for p in self.green_phases
            }
        elif self.green_phases == DEFAULT_GREEN_PHASES:
            self.outgoing_lanes = dict(DEFAULT_OUTGOING_LANES)
        else:
            self.outgoing_lanes = {p: () for p in self.green_phases}

        if phase_directions is not None:
            self.phase_directions: dict[int, tuple[str, ...]] = {
                p: tuple(phase_directions.get(p, ())) for p in self.green_phases
            }
        elif self.green_phases == DEFAULT_GREEN_PHASES:
            self.phase_directions = dict(DEFAULT_PHASE_DIRECTIONS)
        else:
            self.phase_directions = {p: () for p in self.green_phases}

        self.config: MaxPressureConfig = config or MaxPressureConfig()

    def compute_phase_pressures(self, state: TrafficState) -> dict[int, float]:
        """Compute pressure ``P(p)`` for every configured green phase."""
        cfg = self.config
        pressures: dict[int, float] = {}

        for phase in self.green_phases:
            in_lanes = self.incoming_lanes.get(phase, ())
            out_lanes = self.outgoing_lanes.get(phase, ())

            if in_lanes and state.lane_queues:
                upstream_q = float(
                    sum(max(0, state.lane_queues.get(lane, 0)) for lane in in_lanes)
                )
            elif self.phase_directions.get(phase) and state.queue_by_direction:
                upstream_q = float(
                    sum(
                        max(0, state.queue_by_direction.get(d, 0))
                        for d in self.phase_directions[phase]
                    )
                )
            else:
                upstream_q = 0.0

            # Normalize downstream queue by lane-count ratio when outgoing_lane_queues exist
            downstream_q = 0.0
            if cfg.downstream_weight > 0.0 and out_lanes and state.outgoing_lane_queues:
                raw_out_q = float(
                    sum(
                        max(0, state.outgoing_lane_queues.get(lane, 0))
                        for lane in out_lanes
                    )
                )
                scale = (len(in_lanes) / len(out_lanes)) if in_lanes else 1.0
                downstream_q = raw_out_q * scale

            net_queue = upstream_q - cfg.downstream_weight * downstream_q
            if cfg.clip_negative_pressure:
                net_queue = max(0.0, net_queue)

            if in_lanes and state.lane_waiting_times:
                waiting_s = float(
                    sum(
                        max(0.0, state.lane_waiting_times.get(lane, 0.0))
                        for lane in in_lanes
                    )
                )
            elif self.phase_directions.get(phase) and state.waiting_time_by_direction:
                waiting_s = float(
                    sum(
                        max(0.0, state.waiting_time_by_direction.get(d, 0.0))
                        for d in self.phase_directions[phase]
                    )
                )
            else:
                waiting_s = 0.0

            pressure = (
                cfg.saturation_flow_veh_per_s * net_queue
                + cfg.waiting_time_weight * waiting_s
            )
            pressures[phase] = round(pressure, 4)

        return pressures

    def select_phase(
        self, state: TrafficState, current_green: int
    ) -> MaxPressureDecision:
        """Select the target green phase using Max-Pressure with switching hysteresis."""
        if current_green not in self.green_phases:
            raise ValueError(
                f"current_green ({current_green}) is not in {self.green_phases}"
            )

        pressures = self.compute_phase_pressures(state)
        cur_pressure = pressures[current_green]

        # Break ties in favor of keeping the current green phase
        best_phase = current_green
        best_pressure = cur_pressure
        for phase in self.green_phases:
            if pressures[phase] > best_pressure:
                best_pressure = pressures[phase]
                best_phase = phase

        margin = round(best_pressure - cur_pressure, 4)
        should_switch = (
            best_phase != current_green and margin > self.config.switch_threshold
        )
        target_phase = best_phase if should_switch else current_green

        return MaxPressureDecision(
            target_phase=target_phase,
            should_switch=should_switch,
            pressures=pressures,
            best_phase=best_phase,
            pressure_margin=margin,
        )
