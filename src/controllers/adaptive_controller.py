"""Adaptive traffic signal controller integrating Dynamic Webster and Max-Pressure (W2-04).

Reference specifications:
- docs/architecture/algorithm_design_and_controller_contract.md (§3.2–§3.4)
- docs/architecture/vision_and_kpi_schema.md (W1-05)
"""

from __future__ import annotations

from typing import Any, Mapping

from src.optimization.max_pressure import MaxPressureConfig, MaxPressureOptimizer
from src.optimization.webster_optimizer import (
    WebsterAllocation,
    WebsterConfig,
    WebsterOptimizer,
)

from .base_controller import BaseController, ControlAction, TrafficState

VALID_STRATEGIES: frozenset[str] = frozenset({"max_pressure", "webster", "hybrid"})


class AdaptiveController(BaseController):
    """Adaptive traffic signal controller supporting three configurable strategies.

    Strategies (configured via ``adaptive.strategy`` or constructor ``strategy``):
    - ``"max_pressure"`` (default): Acyclic real-time phase selection maximizing
      weighted queue pressure with switching hysteresis.
    - ``"webster"``: Cyclic controller dynamically recomputing optimal cycle
      length and green splits via rolling-window Webster + EMA smoothing.
    - ``"hybrid"``: Combines Dynamic Webster target green budgets with
      Max-Pressure early termination (when queue clears) and green extension
      (when current phase pressure dominates, bounded by ``max_green``).
    """

    CONFIG_SECTION: str | None = "adaptive"

    def __init__(
        self,
        config: Mapping[str, Any],
        strategy: str | None = None,
    ) -> None:
        super().__init__(config, controller_mode="adaptive")

        raw_strategy = (
            strategy
            if strategy is not None
            else self.mode_config.get("strategy", "max_pressure")
        )
        normalized_strategy = str(raw_strategy).strip().lower()
        if normalized_strategy not in VALID_STRATEGIES:
            raise ValueError(
                f"Unsupported adaptive strategy '{raw_strategy}'. "
                f"Expected one of {sorted(VALID_STRATEGIES)}."
            )
        self.strategy: str = normalized_strategy

        default_lost_time = (
            self.yellow_time + self.all_red_time
            if self.manage_yellow_internally
            else 4.0
        )
        webster_cfg = WebsterConfig.from_mapping(
            self.mode_config.get("webster"),
            min_green=self.min_green,
            max_green=self.max_green,
            lost_time_per_phase_s=default_lost_time,
        )
        mp_cfg = MaxPressureConfig.from_mapping(self.mode_config.get("max_pressure"))

        self.webster = WebsterOptimizer(
            green_phases=self.green_phases,
            incoming_lanes=self.incoming_lanes,
            phase_directions=self.phase_directions,
            config=webster_cfg,
        )
        self.max_pressure = MaxPressureOptimizer(
            green_phases=self.green_phases,
            incoming_lanes=self.incoming_lanes,
            outgoing_lanes=self.outgoing_lanes,
            phase_directions=self.phase_directions,
            config=mp_cfg,
        )

        self.dynamic_green_durations: dict[int, float] = {
            p: self.min_green for p in self.green_phases
        }
        self._last_webster_allocation: WebsterAllocation | None = None
        self._webster_updates: int = 0

    def _on_reset(self) -> None:
        if hasattr(self, "webster"):
            self.webster.reset()
        self.dynamic_green_durations = {p: self.min_green for p in self.green_phases}
        self._last_webster_allocation = None
        self._webster_updates = 0

    def get_green_duration_hint(self, phase: int) -> float | None:
        """Return target green duration for ``phase`` based on active strategy."""
        if self.strategy in {"webster", "hybrid"}:
            return self.dynamic_green_durations.get(phase, self.min_green)
        return self.max_green

    def select_action(self, state: TrafficState | Mapping[str, Any]) -> ControlAction:
        """Observe traffic state every step before running BaseController safety FSM."""
        snapshot = (
            state if isinstance(state, TrafficState) else TrafficState.from_dict(state)
        )
        if self.strategy in {"webster", "hybrid"}:
            self.webster.observe(snapshot)
        return super().select_action(snapshot)

    def recompute_webster_durations(self) -> WebsterAllocation:
        """Recompute dynamic green splits from the rolling observation window."""
        alloc = self.webster.compute_allocation()
        self.dynamic_green_durations = dict(alloc.green_durations)
        self._last_webster_allocation = alloc
        self._webster_updates += 1
        return alloc

    def _decide_next_green_phase(self, state: TrafficState) -> int:
        if self.strategy == "max_pressure":
            return self._decide_max_pressure(state)
        if self.strategy == "webster":
            return self._decide_webster(state)
        return self._decide_hybrid(state)

    def _decide_max_pressure(self, state: TrafficState) -> int:
        current_green = self._active_green_phase
        decision = self.max_pressure.select_phase(state, current_green)
        debug = {
            "pressure_margin": decision.pressure_margin,
            **{f"pressure_p{p}": val for p, val in decision.pressures.items()},
        }
        if decision.should_switch:
            self._set_decision_context("max_pressure_switch", debug)
            return decision.target_phase

        self._set_decision_context("max_pressure_keep", debug)
        return current_green

    def _decide_webster(self, state: TrafficState) -> int:
        current_green = self._active_green_phase
        if self._last_webster_allocation is None:
            self.recompute_webster_durations()

        target_duration = self.dynamic_green_durations[current_green]
        alloc = self._last_webster_allocation
        debug = {
            "target_green_s": target_duration,
            "webster_cycle_s": alloc.cycle_length_s if alloc else 0.0,
            "webster_Y": alloc.total_flow_ratio if alloc else 0.0,
        }

        if state.elapsed_phase_time >= target_duration:
            next_phase = self.get_next_cyclic_phase(current_green)
            if next_phase == self.green_phases[0]:
                updated = self.recompute_webster_durations()
                debug["webster_cycle_s"] = updated.cycle_length_s
                debug["webster_Y"] = updated.total_flow_ratio
            self._set_decision_context("webster_cycle", debug)
            return next_phase

        self._set_decision_context("webster_keep", debug)
        return current_green

    def _decide_hybrid(self, state: TrafficState) -> int:
        current_green = self._active_green_phase
        if self._last_webster_allocation is None:
            self.recompute_webster_durations()

        target_duration = self.dynamic_green_durations[current_green]
        decision = self.max_pressure.select_phase(state, current_green)
        cur_queue = self.get_phase_queue(state, current_green)
        cur_pressure = decision.pressures[current_green]
        other_pressures = [
            val for p, val in decision.pressures.items() if p != current_green
        ]
        max_other_pressure = max(other_pressures) if other_pressures else 0.0

        debug = {
            "target_green_s": target_duration,
            "pressure_margin": decision.pressure_margin,
            **{f"pressure_p{p}": val for p, val in decision.pressures.items()},
        }

        # 1. Early termination: current lane queue cleared while another phase needs service
        if cur_queue == 0 and decision.should_switch:
            if decision.target_phase == self.green_phases[0]:
                self.recompute_webster_durations()
            self._set_decision_context("hybrid_early_switch", debug)
            return decision.target_phase

        # 2. Budget reached: extend if current phase strongly dominates, else switch
        if state.elapsed_phase_time >= target_duration:
            dominance = cur_pressure - max_other_pressure
            if (
                cur_queue > 0
                and decision.best_phase == current_green
                and dominance > self.max_pressure.config.switch_threshold
            ):
                self._set_decision_context("hybrid_extend", debug)
                return current_green

            next_phase = (
                decision.best_phase
                if decision.best_phase != current_green
                else self.get_next_cyclic_phase(current_green)
            )
            if next_phase == self.green_phases[0]:
                self.recompute_webster_durations()
            self._set_decision_context("hybrid_cycle_switch", debug)
            return next_phase

        self._set_decision_context("hybrid_keep", debug)
        return current_green
