"""SUMO-TraCI / Libsumo wrapper for step-based traffic signal simulation.

Implements the simulation runner contract defined in
``docs/architecture/algorithm_design_and_controller_contract.md`` (Section 4.2):
- Launches SUMO (``sumo`` or ``sumo-gui``) via ``traci`` or ``libsumo``.
- Runs step-by-step simulation (``step()``) and tracks phase elapsed time.
- Reads waiting vehicle counts and lane metrics from SUMO.
- Switches traffic light phases while holding SUMO internal phase duration
  at ``1e5`` seconds so Python retains full control over phase transitions.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Any, Sequence

logger = logging.getLogger(__name__)

# Hold internal SUMO phase duration high so SUMO never auto-switches phases
# independently of the Python controller (Contract Section 4.2).
PHASE_HOLD_DURATION_S: float = 1e5


class SumoRunnerError(RuntimeError):
    """Raised when SUMO/TraCI initialization or runtime operations fail."""


def _ensure_sumo_tools_on_path() -> None:
    """Add ``$SUMO_HOME/tools`` to ``sys.path`` if ``SUMO_HOME`` is configured."""
    sumo_home = os.environ.get("SUMO_HOME")
    if not sumo_home:
        return
    tools_dir = Path(sumo_home) / "tools"
    if tools_dir.is_dir():
        tools_str = str(tools_dir)
        if tools_str not in sys.path:
            sys.path.append(tools_str)


def _load_backend(backend: str) -> Any:
    """Import and return the requested SUMO Python client (``traci`` or ``libsumo``)."""
    normalized = backend.strip().lower()
    if normalized not in {"traci", "libsumo"}:
        raise ValueError(f"Unsupported SUMO backend '{backend}'. Use 'traci' or 'libsumo'.")

    _ensure_sumo_tools_on_path()

    try:
        if normalized == "libsumo":
            import libsumo as client  # type: ignore[import-not-found]
        else:
            import traci as client  # type: ignore[import-not-found]
    except ImportError as exc:
        raise SumoRunnerError(
            f"Could not import '{normalized}'. Ensure SUMO is installed, "
            f"SUMO_HOME is set, and 'pip install {normalized}' has been run."
        ) from exc

    return client


def _resolve_sumo_binary(gui: bool, explicit_binary: str | None = None) -> str:
    """Resolve the ``sumo`` or ``sumo-gui`` executable path."""
    if explicit_binary:
        return explicit_binary

    binary_name = "sumo-gui" if gui else "sumo"
    exe_suffix = ".exe" if os.name == "nt" else ""

    sumo_home = os.environ.get("SUMO_HOME")
    if sumo_home:
        candidate = Path(sumo_home) / "bin" / f"{binary_name}{exe_suffix}"
        if candidate.is_file():
            return str(candidate)

    # Fallback: check the active Python environment's Scripts/bin directory (e.g. eclipse-sumo in venv)
    venv_candidate = Path(sys.executable).resolve().parent / f"{binary_name}{exe_suffix}"
    if venv_candidate.is_file():
        return str(venv_candidate)

    return binary_name


class SumoRunner:
    """Wrapper managing the SUMO simulation lifecycle and TraCI/Libsumo calls.

    Parameters
    ----------
    sumocfg_path:
        Path to the ``.sumocfg`` file. May also be provided via ``config``.
    tls_id:
        Traffic light ID in the SUMO network (e.g. ``"J0"``). If omitted, the
        first traffic light returned by SUMO on startup is selected.
    gui:
        If ``True``, launch ``sumo-gui``; otherwise run headless ``sumo``.
    step_length:
        Simulation step length in seconds (default ``1.0``).
    max_steps:
        Optional maximum number of steps for ``run()`` / ``is_finished()``.
    backend:
        ``"traci"`` (default) or ``"libsumo"`` for fast headless benchmarks.
    sumo_binary:
        Optional explicit path to the ``sumo`` / ``sumo-gui`` executable.
    additional_args:
        Extra CLI flags forwarded to SUMO.
    config:
        Optional dictionary (e.g. loaded from ``config/simulation_config.yaml``)
        whose values act as defaults when explicit arguments are not passed.
    client:
        Optional pre-built TraCI-compatible client (useful for unit testing).
    """

    def __init__(
        self,
        sumocfg_path: str | Path | None = None,
        tls_id: str | None = None,
        gui: bool | None = None,
        step_length: float | None = None,
        max_steps: int | None = None,
        backend: str | None = None,
        sumo_binary: str | None = None,
        additional_args: Sequence[str] | None = None,
        config: dict[str, Any] | None = None,
        client: Any = None,
    ) -> None:
        cfg = config.get("simulation", config) if config else {}
        paths_cfg = config.get("paths", {}) if config else {}

        resolved_cfg = (
            sumocfg_path
            or cfg.get("sumocfg_path")
            or cfg.get("sumo_config")
            or paths_cfg.get("sumo_config")
            or paths_cfg.get("sumocfg_path")
        )
        if not resolved_cfg:
            raise ValueError(
                "sumocfg_path must be provided directly or via config['simulation']['sumocfg_path'] / config['paths']['sumo_config']."
            )

        self.sumocfg_path = Path(resolved_cfg)
        self.tls_id: str | None = tls_id if tls_id is not None else cfg.get("tls_id")
        self.gui: bool = gui if gui is not None else bool(cfg.get("gui", False))
        self.step_length: float = float(
            step_length if step_length is not None else cfg.get("step_length", 1.0)
        )
        self.max_steps: int | None = (
            max_steps if max_steps is not None else cfg.get("max_steps")
        )
        self.backend: str = (backend or cfg.get("backend", "traci")).strip().lower()
        self.sumo_binary: str | None = sumo_binary or cfg.get("sumo_binary")
        self.additional_args: list[str] = list(
            additional_args if additional_args is not None else cfg.get("additional_args", [])
        )

        if self.gui and self.backend == "libsumo":
            raise ValueError("libsumo does not support SUMO-GUI. Use backend='traci' when gui=True.")

        self._client: Any = client
        self._is_running: bool = False
        self._step_count: int = 0
        self._current_phase: int = 0
        self._elapsed_phase_time: float = 0.0
        self._controlled_lanes: list[str] = []

    @property
    def client(self) -> Any:
        """Return the active TraCI/Libsumo client."""
        if self._client is None:
            raise SumoRunnerError("SUMO client is not initialized. Call start() first.")
        return self._client

    @property
    def is_running(self) -> bool:
        """Return ``True`` if a SUMO simulation session is currently active."""
        return self._is_running

    @property
    def step_count(self) -> int:
        """Return the number of simulation steps executed since ``start()``."""
        return self._step_count

    @property
    def elapsed_phase_time(self) -> float:
        """Return elapsed time (seconds) spent in the current signal phase."""
        return self._elapsed_phase_time

    def start(self) -> None:
        """Start SUMO and establish the TraCI/Libsumo connection."""
        if self._is_running:
            logger.warning("SumoRunner.start() called while simulation is already running.")
            return

        if not self.sumocfg_path.is_file():
            raise FileNotFoundError(f"SUMO config file not found: {self.sumocfg_path}")

        if self._client is None:
            self._client = _load_backend(self.backend)

        binary = _resolve_sumo_binary(self.gui, self.sumo_binary)
        cmd = [
            binary,
            "-c",
            str(self.sumocfg_path),
            "--step-length",
            str(self.step_length),
            "--no-step-log",
            "true",
            *self.additional_args,
        ]

        logger.info("Starting SUMO (%s): %s", self.backend, " ".join(cmd))
        self._client.start(cmd)
        self._is_running = True
        self._step_count = 0

        # Resolve traffic light ID and controlled lanes
        tls_ids = list(self._client.trafficlight.getIDList())
        if not tls_ids:
            self.close()
            raise SumoRunnerError("No traffic lights found in the loaded SUMO network.")

        if self.tls_id is None:
            self.tls_id = tls_ids[0]
            logger.info("Auto-selected traffic light ID: %s", self.tls_id)
        elif self.tls_id not in tls_ids:
            self.close()
            raise SumoRunnerError(
                f"Configured tls_id '{self.tls_id}' not found in network. Available: {tls_ids}"
            )

        self._controlled_lanes = list(
            dict.fromkeys(self._client.trafficlight.getControlledLanes(self.tls_id))
        )
        self._current_phase = int(self._client.trafficlight.getPhase(self.tls_id))
        self._elapsed_phase_time = 0.0

        # Lock internal phase duration so Python controller owns all phase transitions
        self._client.trafficlight.setPhaseDuration(self.tls_id, PHASE_HOLD_DURATION_S)

    def step(self) -> float:
        """Advance the simulation by one step and return current simulation time."""
        self._ensure_running()
        self.client.simulationStep()
        self._step_count += 1

        observed_phase = int(self.client.trafficlight.getPhase(self.tls_id))
        if observed_phase != self._current_phase:
            self._current_phase = observed_phase
            self._elapsed_phase_time = self.step_length
        else:
            self._elapsed_phase_time += self.step_length

        return self.get_sim_time()

    def is_finished(self) -> bool:
        """Return ``True`` when max_steps is reached or no vehicles remain."""
        if not self._is_running:
            return True
        if self.max_steps is not None and self._step_count >= self.max_steps:
            return True
        return int(self.client.simulation.getMinExpectedNumber()) <= 0

    def get_sim_time(self) -> float:
        """Return current SUMO simulation time in seconds."""
        self._ensure_running()
        return float(self.client.simulation.getTime())

    def get_current_phase(self) -> int:
        """Return the active SUMO traffic light phase index."""
        self._ensure_running()
        self._current_phase = int(self.client.trafficlight.getPhase(self.tls_id))
        return self._current_phase

    def get_controlled_lanes(self) -> list[str]:
        """Return unique lane IDs controlled by ``self.tls_id``."""
        self._ensure_running()
        return list(self._controlled_lanes)

    def get_waiting_vehicle_counts(self, lanes: Sequence[str] | None = None) -> dict[str, int]:
        """Return halting (waiting) vehicle count per lane."""
        self._ensure_running()
        target_lanes = list(lanes) if lanes is not None else self._controlled_lanes
        return {
            lane: int(self.client.lane.getLastStepHaltingNumber(lane))
            for lane in target_lanes
        }

    def get_total_waiting_vehicles(self, lanes: Sequence[str] | None = None) -> int:
        """Return total number of waiting vehicles across target lanes."""
        return sum(self.get_waiting_vehicle_counts(lanes).values())

    def get_lane_vehicle_counts(self, lanes: Sequence[str] | None = None) -> dict[str, int]:
        """Return total vehicle count per lane in the last simulation step."""
        self._ensure_running()
        target_lanes = list(lanes) if lanes is not None else self._controlled_lanes
        return {
            lane: int(self.client.lane.getLastStepVehicleNumber(lane))
            for lane in target_lanes
        }

    def get_lane_waiting_times(self, lanes: Sequence[str] | None = None) -> dict[str, float]:
        """Return accumulated waiting time (seconds) per lane."""
        self._ensure_running()
        target_lanes = list(lanes) if lanes is not None else self._controlled_lanes
        return {
            lane: float(self.client.lane.getWaitingTime(lane))
            for lane in target_lanes
        }

    def set_phase(self, phase_id: int, hold_duration: float = PHASE_HOLD_DURATION_S) -> None:
        """Switch traffic light to ``phase_id`` and hold internal duration."""
        self._ensure_running()
        target = int(phase_id)
        self.client.trafficlight.setPhase(self.tls_id, target)
        self.client.trafficlight.setPhaseDuration(self.tls_id, hold_duration)

        if target != self._current_phase:
            self._current_phase = target
            self._elapsed_phase_time = 0.0

    def apply_action(self, action: Any) -> bool:
        """Apply a ``ControlAction`` (dataclass or dict) returned by a controller.

        Returns ``True`` if a phase switch was executed.
        """
        if isinstance(action, dict):
            should_switch = bool(action.get("should_switch", False))
            target_phase = action.get("target_phase")
        else:
            should_switch = bool(getattr(action, "should_switch", False))
            target_phase = getattr(action, "target_phase", None)

        if should_switch and target_phase is not None:
            self.set_phase(int(target_phase))
            return True
        return False

    def build_basic_state(self, lanes: Sequence[str] | None = None) -> dict[str, Any]:
        """Build a basic state dictionary matching ``TrafficState`` fields.

        Useful for standalone ``SumoRunner`` loops before ``StateExtractor``
        (``W2-03``) is wired in.
        """
        self._ensure_running()
        target_lanes = list(lanes) if lanes is not None else self._controlled_lanes
        return {
            "sim_time": self.get_sim_time(),
            "step_length": self.step_length,
            "current_phase": self.get_current_phase(),
            "elapsed_phase_time": self._elapsed_phase_time,
            "lane_queues": self.get_waiting_vehicle_counts(target_lanes),
            "lane_vehicle_counts": self.get_lane_vehicle_counts(target_lanes),
            "lane_waiting_times": self.get_lane_waiting_times(target_lanes),
        }

    def run(
        self,
        controller: Any = None,
        max_steps: int | None = None,
        state_extractor: Any = None,
    ) -> dict[str, Any]:
        """Run a full simulation loop until completion or ``max_steps``.

        Parameters
        ----------
        controller:
            Optional controller exposing ``select_action(state)`` (and
            optionally ``reset()``). When ``None``, SUMO runs without external
            phase overrides.
        max_steps:
            Optional step cap overriding ``self.max_steps`` for this run.
        state_extractor:
            Optional ``StateExtractor`` exposing ``extract(...)``. When omitted,
            ``build_basic_state()`` is passed to ``controller.select_action()``.
        """
        if not self._is_running:
            self.start()

        if controller is not None and hasattr(controller, "reset"):
            controller.reset()

        step_limit = max_steps if max_steps is not None else self.max_steps
        phase_switches = 0

        try:
            while not self.is_finished():
                if step_limit is not None and self._step_count >= step_limit:
                    break

                if controller is not None:
                    if state_extractor is not None:
                        state = state_extractor.extract(
                            sim_time=self.get_sim_time(),
                            step_length=self.step_length,
                            current_phase=self.get_current_phase(),
                            elapsed_phase_time=self._elapsed_phase_time,
                        )
                    else:
                        state = self.build_basic_state()

                    action = controller.select_action(state)
                    if self.apply_action(action):
                        phase_switches += 1

                self.step()
        finally:
            summary = {
                "steps_executed": self._step_count,
                "final_sim_time": self.get_sim_time() if self._is_running else 0.0,
                "phase_switches": phase_switches,
            }
            self.close()

        return summary

    def close(self) -> None:
        """Close the active TraCI/Libsumo connection safely."""
        if self._is_running and self._client is not None:
            try:
                self._client.close()
            except Exception as exc:  # pragma: no cover - defensive cleanup
                logger.warning("Error while closing SUMO connection: %s", exc)
            finally:
                self._is_running = False

    def _ensure_running(self) -> None:
        if not self._is_running:
            raise SumoRunnerError("Simulation is not running. Call start() first.")

    def __enter__(self) -> SumoRunner:
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()
