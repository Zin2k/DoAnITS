"""Read and validate YAML configuration files."""
from pathlib import Path
from typing import Any, Dict
import yaml


class ConfigError(ValueError):
    """Raised when a configuration file is missing or invalid."""


def load_yaml(path: str | Path) -> Dict[str, Any]:
    """Load a YAML file and return its top-level mapping."""
    config_path = Path(path)
    if not config_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy file cấu hình: {config_path}")

    try:
        with config_path.open("r", encoding="utf-8") as file:
            data = yaml.safe_load(file)
    except yaml.YAMLError as exc:
        raise ConfigError(f"File YAML không hợp lệ: {config_path}") from exc

    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError("Nội dung file cấu hình phải là một mapping YAML.")
    return data


def validate_simulation_config(config: Dict[str, Any]) -> None:
    """Validate the essential simulation settings."""
    simulation = config.get("simulation")
    if not isinstance(simulation, dict):
        raise ConfigError("Thiếu mục 'simulation' trong cấu hình.")

    step_length = simulation.get("step_length")
    max_steps = simulation.get("max_steps")

    if not isinstance(step_length, (int, float)) or step_length <= 0:
        raise ConfigError("'simulation.step_length' phải là số dương.")
    if not isinstance(max_steps, int) or max_steps <= 0:
        raise ConfigError("'simulation.max_steps' phải là số nguyên dương.")


def validate_controller_config(config: Dict[str, Any]) -> None:
    """Validate signal timing constraints."""
    controller = config.get("controller")
    fixed = config.get("fixed_time")
    if not isinstance(controller, dict) or not isinstance(fixed, dict):
        raise ConfigError("Thiếu mục 'controller' hoặc 'fixed_time'.")

    green_min = fixed.get("green_min")
    green_max = fixed.get("green_max")
    yellow = fixed.get("yellow")
    all_red = fixed.get("all_red")

    values = (green_min, green_max, yellow, all_red)
    if any(not isinstance(value, (int, float)) for value in values):
        raise ConfigError("Các thông số thời gian đèn phải là số.")
    if green_min <= 0 or green_max < green_min or yellow < 0 or all_red < 0:
        raise ConfigError("Thông số thời gian đèn không hợp lệ.")


def load_project_config(
    simulation_path: str | Path,
    controller_path: str | Path
) -> Dict[str, Dict[str, Any]]:
    """Load both project configuration files and validate them."""
    simulation = load_yaml(simulation_path)
    controller = load_yaml(controller_path)
    validate_simulation_config(simulation)
    validate_controller_config(controller)
    return {"simulation": simulation, "controller": controller}
