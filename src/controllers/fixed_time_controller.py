"""Fixed-time baseline traffic signal controller (W2-02).

Cycles deterministically through all configured green phases with fixed green
durations while inheriting all safety invariants (min_green, max_green,
mandatory yellow & all-red clearances, metrics snapshot) from ``BaseController``.

Reference specifications:
- docs/architecture/algorithm_design_and_controller_contract.md (W1-04, §3.1)
- docs/architecture/controller_integration_prerequisites.md
"""

from __future__ import annotations

from typing import Any, Mapping

from .base_controller import (
    DEFAULT_GREEN_PHASES,
    BaseController,
    TrafficState,
)

# Default green splits matching sumo_env/network/intersection.tll.xml (W1-03)
DEFAULT_FIXED_GREEN_DURATIONS: dict[int, float] = {
    0: 30.0,
    2: 15.0,
    4: 30.0,
    6: 15.0,
}

# Through phases (2 lanes) vs protected left-turn phases (1 lane) ratio = 2:1
DEFAULT_PHASE_WEIGHTS: dict[int, float] = {
    0: 2.0,
    2: 1.0,
    4: 2.0,
    6: 1.0,
}


class FixedTimeController(BaseController):
    """Deterministic round-robin fixed-cycle controller used as benchmark baseline.

    Supports three configuration modes (in priority order):
    1. Explicit per-phase durations via ``fixed_time.green_durations`` (W1-04 YAML).
    2. Automatic split from ``fixed_time.cycle_length`` (W1-02 YAML) minus
       yellow and all-red clearances, weighted by ``fixed_time.phase_weights``
       (defaulting to a 2:1 through-to-left split for the 4-phase intersection).
    3. Built-in defaults matching ``sumo_env/network/intersection.tll.xml``
       (30s / 15s / 30s / 15s, clamped to ``[min_green, max_green]``).
    """

    CONFIG_SECTION: str | None = "fixed_time"

    def __init__(self, config: Mapping[str, Any]) -> None:
        super().__init__(config, controller_mode="fixed_time")
        self.green_durations: dict[int, float] = self._resolve_green_durations()

    @property
    def cycle_length_s(self) -> float:
        """Total effective cycle length in seconds (green + clearance intervals)."""
        clearance_per_phase = (
            self.yellow_time + self.all_red_time
            if self.manage_yellow_internally
            else 0.0
        )
        return round(
            sum(self.green_durations.values())
            + len(self.green_phases) * clearance_per_phase,
            4,
        )

    def get_green_duration_hint(self, phase: int) -> float | None:
        """Return the configured fixed green duration for ``phase``."""
        return self.green_durations.get(phase, self.max_green)

    def _decide_next_green_phase(self, state: TrafficState) -> int:
        current_green = self._active_green_phase
        target_duration = self.green_durations[current_green]

        if state.elapsed_phase_time >= target_duration:
            next_phase = self.get_next_cyclic_phase(current_green)
            self._set_decision_context(
                reason="fixed_cycle",
                debug_info={
                    "target_green_s": target_duration,
                    "elapsed_s": state.elapsed_phase_time,
                },
            )
            return next_phase

        self._set_decision_context(
            reason="fixed_cycle_keep",
            debug_info={
                "target_green_s": target_duration,
                "remaining_s": round(target_duration - state.elapsed_phase_time, 4),
            },
        )
        return current_green

    def _resolve_green_durations(self) -> dict[int, float]:
        raw_durations = self.mode_config.get("green_durations")
        if raw_durations is not None:
            return self._parse_explicit_durations(raw_durations)

        raw_cycle = self.mode_config.get("cycle_length")
        if raw_cycle is not None:
            return self._split_cycle_length(float(raw_cycle))

        if self.green_phases == DEFAULT_GREEN_PHASES:
            return {
                p: self._clamp_green(DEFAULT_FIXED_GREEN_DURATIONS[p])
                for p in self.green_phases
            }

        return {p: self.min_green for p in self.green_phases}

    def _parse_explicit_durations(
        self, raw_durations: Mapping[Any, Any]
    ) -> dict[int, float]:
        parsed = {int(k): float(v) for k, v in raw_durations.items()}
        missing = [p for p in self.green_phases if p not in parsed]
        if missing:
            raise ValueError(
                f"fixed_time.green_durations missing entries for green phases: {missing}"
            )

        durations: dict[int, float] = {}
        for phase in self.green_phases:
            val = parsed[phase]
            if val < self.min_green or val > self.max_green:
                raise ValueError(
                    f"fixed_time.green_durations[{phase}]={val} must lie within "
                    f"[{self.min_green}, {self.max_green}]"
                )
            durations[phase] = val
        return durations

    def _split_cycle_length(self, cycle_length: float) -> dict[int, float]:
        if cycle_length <= 0:
            raise ValueError(f"fixed_time.cycle_length must be > 0, got {cycle_length}")

        clearance_per_phase = (
            self.yellow_time + self.all_red_time
            if self.manage_yellow_internally
            else 0.0
        )
        total_clearance = len(self.green_phases) * clearance_per_phase
        green_budget = cycle_length - total_clearance
        if green_budget <= 0:
            raise ValueError(
                f"fixed_time.cycle_length ({cycle_length}s) must exceed total "
                f"clearance time ({total_clearance}s)."
            )

        weights = self._resolve_phase_weights()
        weight_sum = sum(weights.values())

        # Allocate integer seconds when green_budget is an integer so step=1s
        # cycles match cycle_length exactly without drift.
        raw_alloc = {
            p: green_budget * (weights[p] / weight_sum) for p in self.green_phases
        }
        if abs(green_budget - round(green_budget)) < 1e-6:
            int_budget = int(round(green_budget))
            floored = {p: int(raw_alloc[p]) for p in self.green_phases}
            remainder = int_budget - sum(floored.values())
            order = sorted(
                self.green_phases,
                key=lambda p: (raw_alloc[p] - floored[p], weights[p]),
                reverse=True,
            )
            for idx in range(remainder):
                floored[order[idx % len(order)]] += 1
            return {p: self._clamp_green(float(floored[p])) for p in self.green_phases}

        return {p: self._clamp_green(round(raw_alloc[p], 4)) for p in self.green_phases}

    def _resolve_phase_weights(self) -> dict[int, float]:
        raw_weights = self.mode_config.get("phase_weights")
        if raw_weights is not None:
            parsed = {int(k): float(v) for k, v in raw_weights.items()}
            missing = [p for p in self.green_phases if p not in parsed]
            if missing:
                raise ValueError(
                    f"fixed_time.phase_weights missing entries for green phases: {missing}"
                )
            if any(v <= 0 for v in parsed.values()):
                raise ValueError("fixed_time.phase_weights values must be > 0.")
            return {p: parsed[p] for p in self.green_phases}

        if self.green_phases == DEFAULT_GREEN_PHASES:
            return dict(DEFAULT_PHASE_WEIGHTS)

        return {p: 1.0 for p in self.green_phases}

    def _clamp_green(self, duration: float) -> float:
        return min(max(duration, self.min_green), self.max_green)
